use serde::{Deserialize, Serialize};
use std::{collections::{BTreeMap, HashMap, VecDeque}, fs, path::{Path, PathBuf}, process::Stdio, sync::Arc};
use sysinfo::{Disks, System};
use tokio::{io::{AsyncBufReadExt, AsyncWriteExt, BufReader}, process::{Child, ChildStdin, Command}, sync::{Mutex, RwLock}, time::{sleep, Duration}};
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ServerConfig {
    pub instance: String, pub watchdog: bool, pub lan_broadcast: bool, pub xbox_ip: String,
    pub auto_backup_hours: u64, pub discord_enabled: bool, pub discord_webhook: String,
    pub discord_token: String, pub discord_channel: String, pub discord_admins: String,
    pub theme: String, pub lang: String,
    #[serde(default = "default_ram")] pub java_ram_mb: u64,
}
fn default_ram() -> u64 { 2048 }
impl Default for ServerConfig {
    fn default() -> Self {
        Self { instance: "default".into(), watchdog: true, lan_broadcast: true, xbox_ip: String::new(), auto_backup_hours: 0, discord_enabled: false, discord_webhook: String::new(), discord_token: String::new(), discord_channel: String::new(), discord_admins: String::new(), theme: "Cyber Teal".into(), lang: "EN".into(), java_ram_mb: 2048 }
    }
}
#[derive(Debug, Clone, Serialize)]
pub struct StatusSnapshot {
    pub running: bool, pub ready: bool, pub edition: String, pub software: String, pub instance: String, pub running_instances: Vec<String>,
    pub players: Vec<String>, pub cpu_pct: f32, pub ram_used_mb: u64, pub ram_total_mb: u64, pub disk_free_gb: u64,
}
pub struct InstanceRuntime {
    pub running: RwLock<bool>, pub ready: RwLock<bool>, pub stop_requested: RwLock<bool>,
    pub players: RwLock<Vec<String>>, pub logs: Mutex<VecDeque<(u64, String)>>, pub next_log_id: Mutex<u64>,
    pub stdin_tx: Mutex<Option<ChildStdin>>, pub child: Mutex<Option<Child>>,
}
impl InstanceRuntime {
    pub fn new() -> Arc<Self> {
        Arc::new(Self { running: RwLock::new(false), ready: RwLock::new(false), stop_requested: RwLock::new(false), players: RwLock::new(Vec::new()), logs: Mutex::new(VecDeque::with_capacity(2000)), next_log_id: Mutex::new(1), stdin_tx: Mutex::new(None), child: Mutex::new(None) })
    }
}
pub struct ServerState {
    pub home_dir: PathBuf, pub servers_dir: PathBuf, pub current_instance: RwLock<String>,
    pub runtimes: RwLock<HashMap<String, Arc<InstanceRuntime>>>, pub cfg: RwLock<ServerConfig>,
}
impl ServerState {
    pub fn new() -> Arc<Self> {
        let home = std::env::var("HOME").unwrap_or_else(|_| "/root".into());
        let home_dir = std::env::var("VOXELPANEL_HOME").map(PathBuf::from).unwrap_or_else(|_| PathBuf::from(&home).join("voxelpanel"));
        let servers_dir = std::env::var("VOXELPANEL_SERVERS").map(PathBuf::from).unwrap_or_else(|_| PathBuf::from(&home).join("voxelpanel_servers"));
        let _ = fs::create_dir_all(&home_dir);
        let _ = fs::create_dir_all(&servers_dir);
        let cfg: ServerConfig = fs::read_to_string(home_dir.join("panel_config.json")).ok().and_then(|s| serde_json::from_str(&s).ok()).unwrap_or_default();
        let cur = if cfg.instance.is_empty() || cfg.instance == "default" { "bedrock-server".into() } else { cfg.instance.clone() };
        let mut map = HashMap::new();
        map.insert("default".into(), InstanceRuntime::new());
        map.insert(cur.clone(), InstanceRuntime::new());
        Arc::new(Self { home_dir, servers_dir, current_instance: RwLock::new(cur), runtimes: RwLock::new(map), cfg: RwLock::new(cfg) })
    }
    pub async fn runtime_for(&self, name: &str) -> Arc<InstanceRuntime> {
        let key = if name.is_empty() { "default" } else { name };
        if let Some(rt) = self.runtimes.read().await.get(key) { return rt.clone(); }
        let mut g = self.runtimes.write().await;
        g.entry(key.to_string()).or_insert_with(InstanceRuntime::new).clone()
    }
    pub async fn active_runtime(&self) -> Arc<InstanceRuntime> {
        let inst = self.current_instance.read().await.clone();
        self.runtime_for(&inst).await
    }
    pub async fn active_dir(&self) -> PathBuf {
        let inst = self.current_instance.read().await.clone();
        self.resolve_instance_dir(&inst)
    }
    pub fn detect_software(dir: &Path) -> String {
        if let Ok(txt) = fs::read_to_string(dir.join("voxelpanel.json")) {
            if let Ok(v) = serde_json::from_str::<serde_json::Value>(&txt) {
                if let Some(s) = v["software"].as_str() { return s.to_string(); }
            }
        }
        if dir.join("pumpkin").is_file() || dir.join("pumpkin.exe").is_file() { "pumpkin".into() }
        else if dir.join("PocketMine-MP.phar").is_file() { "pmmp".into() }
        else if dir.join("server.jar").is_file() || dir.join("eula.txt").is_file() { "paper".into() }
        else { "bds".into() }
    }
    pub fn detect_edition(dir: &Path) -> &'static str {
        let sw = Self::detect_software(dir);
        if matches!(sw.as_str(), "paper" | "purpur" | "fabric" | "vanilla" | "pumpkin") { "java" } else { "bedrock" }
    }
    pub fn resolve_instance_dir(&self, name: &str) -> PathBuf {
        if name.is_empty() || name == "default" {
            return self.servers_dir.join("bedrock-server");
        }
        if name.contains('/') || name.contains('\\') || name == "." || name == ".." {
            return self.servers_dir.join("bedrock-server");
        }
        let cand = self.servers_dir.join(name);
        if cand.is_symlink() { self.home_dir.clone() } else { cand }
    }
    pub fn list_instances(&self) -> Vec<String> {
        let mut out = Vec::new();
        if let Ok(rd) = fs::read_dir(&self.servers_dir) {
            let mut extra: Vec<String> = rd.flatten().filter_map(|e| {
                let p = e.path();
                if p.is_dir() && !p.is_symlink() { e.file_name().into_string().ok() } else { None }
            }).collect();
            extra.sort();
            out.extend(extra);
        }
        out
    }
    pub fn create_java_instance(&self, raw_name: &str, gamemode: &str, difficulty: &str) -> Result<String, String> {
        let clean: String = raw_name.trim().chars().filter(|c| c.is_ascii_alphanumeric() || *c == '-' || *c == '_').collect();
        if clean.is_empty() || clean == "default" { return Err("Invalid instance name".into()); }
        let dst = self.servers_dir.join(&clean);
        if dst.exists() { return Err(format!("Instance '{clean}' already exists")); }
        fs::create_dir_all(dst.join("plugins")).map_err(|e| e.to_string())?;
        fs::write(dst.join("eula.txt"), "eula=true\n").map_err(|e| e.to_string())?;
        let mut used = std::collections::HashSet::new();
        for inst in self.list_instances() {
            let p = Self::read_props(&self.resolve_instance_dir(&inst));
            if let Some(v) = p.get("server-port").and_then(|x| x.parse::<u16>().ok()) { used.insert(v); }
        }
        let mut port: u16 = 25565;
        while used.contains(&port) { port += 1; }
        let mut props = BTreeMap::new();
        props.insert("motd".into(), format!("VoxelPanel Java - {clean}"));
        props.insert("server-port".into(), port.to_string());
        props.insert("gamemode".into(), gamemode.into());
        props.insert("difficulty".into(), difficulty.into());
        props.insert("max-players".into(), "20".into());
        props.insert("view-distance".into(), "12".into());
        props.insert("online-mode".into(), "true".into());
        Self::write_props(&dst, &props).map_err(|e| e.to_string())?;
        Ok(clean)
    }
    pub fn create_instance(&self, raw_name: &str, gamemode: &str, difficulty: &str) -> Result<String, String> {
        let clean: String = raw_name.trim().chars().filter(|c| c.is_ascii_alphanumeric() || *c == '-' || *c == '_').collect();
        if clean.is_empty() || clean == "default" { return Err("Invalid instance name".into()); }
        let dst = self.servers_dir.join(&clean);
        if dst.exists() { return Err(format!("Instance '{clean}' already exists")); }
        fs::create_dir_all(&dst).map_err(|e| e.to_string())?;
        let skip = ["worlds", "backups", "voxelpanel", "bedrockforge", "gui.py", "panel_config.json", "voxelpanel.json"];
        let tpl = self.servers_dir.join("bedrock-server");
        if let Ok(rd) = fs::read_dir(&tpl) {
            for e in rd.flatten() {
                let name = e.file_name().to_string_lossy().to_string();
                if skip.contains(&name.as_str()) || name.starts_with("worlds_pre_restore") { continue; }
                let src = e.path();
                let target = dst.join(&name);
                if src.is_file() { let _ = fs::copy(&src, &target); }
                else if src.is_dir() && !src.is_symlink() { let _ = copy_dir_recursive(&src, &target); }
            }
        }
        let mut used = std::collections::HashSet::new();
        for inst in self.list_instances() {
            let p = Self::read_props(&self.resolve_instance_dir(&inst));
            if let Some(v) = p.get("server-port").and_then(|s| s.parse::<u16>().ok()) { used.insert(v); }
        }
        let mut port: u16 = 19134;
        while used.contains(&port) { port += 2; }
        let mut props = Self::read_props(&dst);
        props.insert("server-name".into(), format!("VoxelPanel - {clean}"));
        props.insert("server-port".into(), port.to_string());
        props.insert("server-portv6".into(), (port + 1).to_string());
        props.insert("gamemode".into(), gamemode.into());
        props.insert("difficulty".into(), difficulty.into());
        Self::write_props(&dst, &props).map_err(|e| e.to_string())?;
        Ok(clean)
    }
    pub async fn push_log(&self, line: impl Into<String>) {
        let rt = self.active_runtime().await;
        Self::push_rt_log(&rt, line).await;
    }
    pub async fn push_rt_log(rt: &InstanceRuntime, line: impl Into<String>) {
        let mut id_g = rt.next_log_id.lock().await;
        let id = *id_g;
        *id_g += 1;
        drop(id_g);
        let mut logs = rt.logs.lock().await;
        if logs.len() >= 2000 { logs.pop_front(); }
        logs.push_back((id, line.into()));
    }
    pub async fn logs_since(&self, since: u64) -> (Vec<(u64, String)>, u64) {
        let rt = self.active_runtime().await;
        let logs = rt.logs.lock().await;
        let next = *rt.next_log_id.lock().await;
        (logs.iter().filter(|(id, _)| *id >= since).cloned().collect(), next)
    }
    pub async fn save_cfg(&self) {
        if let Ok(txt) = serde_json::to_string_pretty(&*self.cfg.read().await) {
            let _ = fs::write(self.home_dir.join("panel_config.json"), txt);
        }
    }
    pub fn read_props(dir: &Path) -> BTreeMap<String, String> {
        let mut map = BTreeMap::new();
        if let Ok(txt) = fs::read_to_string(dir.join("server.properties")) {
            for line in txt.lines() {
                let t = line.trim();
                if !t.is_empty() && !t.starts_with('#') {
                    if let Some((k, v)) = t.split_once('=') { map.insert(k.trim().to_string(), v.trim().to_string()); }
                }
            }
        }
        map
    }
    pub fn write_props(dir: &Path, updates: &BTreeMap<String, String>) -> std::io::Result<()> {
        let p = dir.join("server.properties");
        let existing = fs::read_to_string(&p).unwrap_or_default();
        let mut seen = std::collections::HashSet::new();
        let mut out = Vec::new();
        for line in existing.lines() {
            let t = line.trim();
            if !t.is_empty() && !t.starts_with('#') {
                if let Some((k, _)) = t.split_once('=') {
                    let key = k.trim();
                    if let Some(val) = updates.get(key) { out.push(format!("{key}={val}")); seen.insert(key.to_string()); continue; }
                }
            }
            out.push(line.to_string());
        }
        for (k, v) in updates { if !seen.contains(k) { out.push(format!("{k}={v}")); } }
        fs::write(p, out.join("\n") + "\n")
    }
    pub async fn is_active_running(&self) -> bool { *self.active_runtime().await.running.read().await }
    pub async fn translate_cmd(&self, raw: &str) -> String {
        let dir = self.active_dir().await;
        let trimmed = raw.trim();
        if Self::detect_edition(&dir) != "java" {
            return trimmed.to_string();
        }
        let mut out = trimmed.to_string();
        if let Some(rest) = out.strip_prefix("allowlist ") {
            out = format!("whitelist {rest}");
        } else if out == "save hold" || out == "save resume" {
            out = "save-all".into();
        } else if out == "querytarget @a" {
            out = "execute as @a run data get entity @s Pos".into();
        }
        for (b_rule, j_rule) in [
            ("keepinventory", "keepInventory"),
            ("mobgriefing", "mobGriefing"),
            ("dofiretick", "doFireTick"),
            ("naturalregeneration", "naturalRegeneration"),
            ("dodaylightcycle", "doDaylightCycle"),
            ("doweathercycle", "doWeatherCycle"),
            ("domobspawning", "doMobSpawning"),
            ("commandblocksenabled", "commandBlockOutput"),
        ] {
            out = out.replace(&format!("gamerule {b_rule} "), &format!("gamerule {j_rule} "));
        }
        out
    }
    pub async fn send_cmd(&self, cmd: &str) -> Result<(), String> {
        let final_cmd = self.translate_cmd(cmd).await;
        let rt = self.active_runtime().await;
        let mut guard = rt.stdin_tx.lock().await;
        if let Some(stdin) = guard.as_mut() {
            let line = format!("{final_cmd}\n");
            stdin.write_all(line.as_bytes()).await.map_err(|e| e.to_string())?;
            stdin.flush().await.map_err(|e| e.to_string())?;
            Ok(())
        } else { Err("Server is not running".into()) }
    }
    pub fn start_instance<'a>(self: &'a Arc<Self>, inst_name: String) -> std::pin::Pin<Box<dyn std::future::Future<Output = Result<(), String>> + Send + 'a>> {
        Box::pin(async move {
            let rt = self.runtime_for(&inst_name).await;
            if *rt.running.read().await { return Err(format!("Instance '{inst_name}' is already running")); }
            let dir = self.resolve_instance_dir(&inst_name);
            if let Ok(gp) = std::env::var("VOXELPANEL_GAME_PORT") {
                let gp = gp.trim().to_string();
                if !gp.is_empty() {
                    let mut p = Self::read_props(&dir);
                    p.insert("server-port".into(), gp);
                    let _ = Self::write_props(&dir, &p);
                }
            }
            let edition = Self::detect_edition(&dir);
            let sw = Self::detect_software(&dir);
            let mut cmd = if sw == "pumpkin" {
                let pbin = if cfg!(windows) { "pumpkin.exe" } else { "pumpkin" };
                let exe = dir.join(pbin);
                if !exe.is_file() { return Err("PumpkinMC binary not found".into()); }
                Command::new(&exe)
            } else if sw == "pmmp" {
                let phar = dir.join("PocketMine-MP.phar");
                if !phar.is_file() { return Err("PocketMine-MP.phar not found".into()); }
                let php = if dir.join("bin/php7/bin/php").is_file() { dir.join("bin/php7/bin/php").to_string_lossy().to_string() } else { "php".into() };
                let mut c = Command::new(php);
                c.args(["PocketMine-MP.phar", "--no-wizard"]);
                c
            } else if edition == "java" {
                let jar = dir.join("server.jar");
                if !jar.is_file() { return Err(format!("Java server.jar not found at {}", jar.display())); }
                let _ = fs::write(dir.join("eula.txt"), "eula=true\n");
                let max_cap = std::env::var("VOXELPANEL_MAX_RAM").ok().and_then(|v| v.parse::<u64>().ok()).unwrap_or(16384);
                let ram = self.cfg.read().await.java_ram_mb.max(512).min(max_cap);
                let mut c = Command::new("java");
                c.args([format!("-Xms512M"), format!("-Xmx{ram}M"), "-jar".into(), "server.jar".into(), "nogui".into()]);
                c
            } else {
                let exe_name = if cfg!(windows) { "bedrock_server.exe" } else { "bedrock_server" };
                let exe = dir.join(exe_name);
                if !exe.is_file() { return Err(format!("Bedrock binary not found at {}", exe.display())); }
                let mut c = Command::new(&exe);
                c.env("LD_LIBRARY_PATH", ".");
                c
            };
            *rt.stop_requested.write().await = false;
            *rt.running.write().await = true;
            *rt.ready.write().await = false;
            rt.players.write().await.clear();
            Self::push_rt_log(&rt, format!("[VoxelPanel] Starting '{inst_name}' ({edition}) in {}...", dir.display())).await;
            cmd.current_dir(&dir).stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::piped());
            let mut child = cmd.spawn().map_err(|e| {
                let r = rt.clone();
                tokio::spawn(async move { *r.running.write().await = false; });
                format!("Failed to spawn server: {e}")
            })?;
            *rt.stdin_tx.lock().await = child.stdin.take();
            let stdout = child.stdout.take();
            let stderr = child.stderr.take();
            *rt.child.lock().await = Some(child);
            if let Some(out) = stdout {
                let r = rt.clone();
                tokio::spawn(async move {
                    let mut lines = BufReader::new(out).lines();
                    while let Ok(Some(line)) = lines.next_line().await {
                        if line.contains("Server started.") || (line.contains("Done (") && line.contains("For help, type")) {
                            *r.ready.write().await = true;
                        }
                        if let Some(rest) = line.split("Player connected: ").nth(1) {
                            if let Some(name) = rest.split(',').next() {
                                let n = name.trim().to_string();
                                let mut pl = r.players.write().await;
                                if !pl.contains(&n) { pl.push(n); }
                            }
                        } else if let Some(rest) = line.split("Player disconnected: ").nth(1) {
                            if let Some(name) = rest.split(',').next() {
                                let n = name.trim();
                                r.players.write().await.retain(|p| p != n);
                            }
                        } else if line.contains(" joined the game") {
                            if let Some(name) = line.split(" joined the game").next().and_then(|p| p.split_whitespace().last()) {
                                let n = name.trim().to_string();
                                let mut pl = r.players.write().await;
                                if !pl.contains(&n) { pl.push(n); }
                            }
                        } else if line.contains(" left the game") {
                            if let Some(name) = line.split(" left the game").next().and_then(|p| p.split_whitespace().last()) {
                                let n = name.trim();
                                r.players.write().await.retain(|p| p != n);
                            }
                        }
                        Self::push_rt_log(&r, line).await;
                    }
                });
            }
            if let Some(err) = stderr {
                let r = rt.clone();
                tokio::spawn(async move {
                    let mut lines = BufReader::new(err).lines();
                    while let Ok(Some(line)) = lines.next_line().await { Self::push_rt_log(&r, format!("[STDERR] {line}")).await; }
                });
            }
            let st = self.clone();
            let r = rt.clone();
            let iname = inst_name.clone();
            tokio::spawn(async move {
                loop {
                    sleep(Duration::from_millis(500)).await;
                    let exited = {
                        let mut cg = r.child.lock().await;
                        if let Some(c) = cg.as_mut() { match c.try_wait() { Ok(Some(s)) => { *cg = None; Some(s) } _ => None } }
                        else { break; }
                    };
                    if let Some(status) = exited {
                        *r.stdin_tx.lock().await = None;
                        *r.running.write().await = false;
                        *r.ready.write().await = false;
                        r.players.write().await.clear();
                        Self::push_rt_log(&r, format!("[VoxelPanel] '{iname}' exited ({status})")).await;
                        if !*r.stop_requested.read().await && st.cfg.read().await.watchdog {
                            Self::push_rt_log(&r, "[Watchdog] Unexpected exit — restarting in 3s...").await;
                            sleep(Duration::from_secs(3)).await;
                            let _ = st.start_instance(iname.clone()).await;
                        }
                        break;
                    }
                }
            });
            Ok(())
        })
    }
    pub async fn start_server(self: &Arc<Self>) -> Result<(), String> {
        let inst = self.current_instance.read().await.clone();
        self.start_instance(inst).await
    }
    pub async fn stop_server(&self) -> Result<(), String> {
        let rt = self.active_runtime().await;
        *rt.stop_requested.write().await = true;
        if *rt.running.read().await {
            let _ = self.send_cmd("stop").await;
            Self::push_rt_log(&rt, "[VoxelPanel] Sent graceful stop command...").await;
            for _ in 0..30 {
                sleep(Duration::from_millis(300)).await;
                if !*rt.running.read().await { return Ok(()); }
            }
            if let Some(mut c) = rt.child.lock().await.take() { let _ = c.kill().await; }
            *rt.running.write().await = false;
            *rt.ready.write().await = false;
        }
        Ok(())
    }
    pub async fn status(&self) -> StatusSnapshot {
        let inst = self.current_instance.read().await.clone();
        let rt = self.runtime_for(&inst).await;
        let mut running_instances = Vec::new();
        for (k, v) in self.runtimes.read().await.iter() { if *v.running.read().await { running_instances.push(k.clone()); } }
        running_instances.sort();
        let mut sys = System::new_all();
        sys.refresh_all();
        let disks = Disks::new_with_refreshed_list();
        let disk_free_gb = disks.iter().map(|d| d.available_space() / 1_073_741_824).max().unwrap_or(0);
        let d = self.resolve_instance_dir(&inst);
        let edition = Self::detect_edition(&d).to_string();
        let software = Self::detect_software(&d);
        StatusSnapshot { running: *rt.running.read().await, ready: *rt.ready.read().await, edition, software, instance: inst, running_instances, players: rt.players.read().await.clone(), cpu_pct: sys.global_cpu_usage(), ram_used_mb: sys.used_memory() / 1_048_576, ram_total_mb: sys.total_memory() / 1_048_576, disk_free_gb }
    }
}
fn copy_dir_recursive(src: &Path, dst: &Path) -> std::io::Result<()> {
    fs::create_dir_all(dst)?;
    for entry in fs::read_dir(src)? {
        let entry = entry?;
        let ty = entry.file_type()?;
        if ty.is_dir() { copy_dir_recursive(&entry.path(), &dst.join(entry.file_name()))?; }
        else { fs::copy(entry.path(), dst.join(entry.file_name()))?; }
    }
    Ok(())
}
