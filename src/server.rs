use serde::{Deserialize, Serialize};
use std::{
    collections::{BTreeMap, VecDeque},
    fs,
    path::{Path, PathBuf},
    process::Stdio,
    sync::Arc,
};
use sysinfo::{Disks, System};
use tokio::{
    io::{AsyncBufReadExt, AsyncWriteExt, BufReader},
    process::{Child, ChildStdin, Command},
    sync::{Mutex, RwLock},
    time::{sleep, Duration},
};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ServerConfig {
    pub instance: String,
    pub watchdog: bool,
    pub lan_broadcast: bool,
    pub xbox_ip: String,
    pub auto_backup_hours: u64,
    pub discord_enabled: bool,
    pub discord_webhook: String,
    pub discord_token: String,
    pub discord_channel: String,
    pub discord_admins: String,
    pub theme: String,
    pub lang: String,
}

impl Default for ServerConfig {
    fn default() -> Self {
        Self {
            instance: "default".into(),
            watchdog: true,
            lan_broadcast: true,
            xbox_ip: String::new(),
            auto_backup_hours: 0,
            discord_enabled: false,
            discord_webhook: String::new(),
            discord_token: String::new(),
            discord_channel: String::new(),
            discord_admins: String::new(),
            theme: "Cyber Teal".into(),
            lang: "EN".into(),
        }
    }
}

#[derive(Debug, Clone, Serialize)]
pub struct StatusSnapshot {
    pub running: bool,
    pub ready: bool,
    pub instance: String,
    pub players: Vec<String>,
    pub cpu_pct: f32,
    pub ram_used_mb: u64,
    pub ram_total_mb: u64,
    pub disk_free_gb: u64,
}

pub struct ServerState {
    pub home_dir: PathBuf,
    pub servers_dir: PathBuf,
    pub current_instance: RwLock<String>,
    pub running: RwLock<bool>,
    pub ready: RwLock<bool>,
    pub stop_requested: RwLock<bool>,
    pub players: RwLock<Vec<String>>,
    pub logs: Mutex<VecDeque<(u64, String)>>,
    pub next_log_id: Mutex<u64>,
    pub stdin_tx: Mutex<Option<ChildStdin>>,
    pub child: Mutex<Option<Child>>,
    pub cfg: RwLock<ServerConfig>,
}

impl ServerState {
    pub fn new() -> Arc<Self> {
        let home = std::env::var("HOME").unwrap_or_else(|_| "/root".into());
        let home_dir = std::env::var("BEDROCKFORGE_HOME")
            .map(PathBuf::from)
            .unwrap_or_else(|_| PathBuf::from(&home).join("mcserver"));
        let servers_dir = std::env::var("BEDROCKFORGE_SERVERS")
            .map(PathBuf::from)
            .unwrap_or_else(|_| PathBuf::from(&home).join("bedrockforge_servers"));
        let _ = fs::create_dir_all(&home_dir);
        let _ = fs::create_dir_all(&servers_dir);

        let cfg: ServerConfig = fs::read_to_string(home_dir.join("panel_config.json"))
            .ok()
            .and_then(|s| serde_json::from_str(&s).ok())
            .unwrap_or_default();

        Arc::new(Self {
            home_dir,
            servers_dir,
            current_instance: RwLock::new("default".into()),
            running: RwLock::new(false),
            ready: RwLock::new(false),
            stop_requested: RwLock::new(false),
            players: RwLock::new(Vec::new()),
            logs: Mutex::new(VecDeque::with_capacity(2000)),
            next_log_id: Mutex::new(1),
            stdin_tx: Mutex::new(None),
            child: Mutex::new(None),
            cfg: RwLock::new(cfg),
        })
    }

    pub async fn active_dir(&self) -> PathBuf {
        let inst = self.current_instance.read().await.clone();
        self.resolve_instance_dir(&inst)
    }

    pub fn resolve_instance_dir(&self, name: &str) -> PathBuf {
        if name.is_empty() || name == "default" || name.contains('/') || name.contains('\\') || name == "." || name == ".." {
            return self.home_dir.clone();
        }
        let cand = self.servers_dir.join(name);
        if cand.is_symlink() { self.home_dir.clone() } else { cand }
    }

    pub fn list_instances(&self) -> Vec<String> {
        let mut out = vec!["default".to_string()];
        if let Ok(rd) = fs::read_dir(&self.servers_dir) {
            let mut extra: Vec<String> = rd
                .flatten()
                .filter_map(|e| {
                    let p = e.path();
                    if p.is_dir() && !p.is_symlink() { e.file_name().into_string().ok() } else { None }
                })
                .collect();
            extra.sort();
            out.extend(extra);
        }
        out
    }

    pub async fn push_log(&self, line: impl Into<String>) {
        let mut id_g = self.next_log_id.lock().await;
        let id = *id_g;
        *id_g += 1;
        drop(id_g);
        let mut logs = self.logs.lock().await;
        if logs.len() >= 2000 { logs.pop_front(); }
        logs.push_back((id, line.into()));
    }

    pub async fn logs_since(&self, since: u64) -> (Vec<(u64, String)>, u64) {
        let logs = self.logs.lock().await;
        let next = *self.next_log_id.lock().await;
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
                    if let Some((k, v)) = t.split_once('=') {
                        map.insert(k.trim().to_string(), v.trim().to_string());
                    }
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
                    if let Some(val) = updates.get(key) {
                        out.push(format!("{key}={val}"));
                        seen.insert(key.to_string());
                        continue;
                    }
                }
            }
            out.push(line.to_string());
        }
        for (k, v) in updates {
            if !seen.contains(k) { out.push(format!("{k}={v}")); }
        }
        fs::write(p, out.join("\n") + "\n")
    }

    pub async fn send_cmd(&self, cmd: &str) -> Result<(), String> {
        let mut guard = self.stdin_tx.lock().await;
        if let Some(stdin) = guard.as_mut() {
            let line = format!("{}\n", cmd.trim());
            stdin.write_all(line.as_bytes()).await.map_err(|e| e.to_string())?;
            stdin.flush().await.map_err(|e| e.to_string())?;
            Ok(())
        } else {
            Err("Server is not running".into())
        }
    }

    pub fn start_server<'a>(self: &'a Arc<Self>) -> std::pin::Pin<Box<dyn std::future::Future<Output = Result<(), String>> + Send + 'a>> {
        Box::pin(async move {
        if *self.running.read().await { return Err("Server is already running".into()); }
        let dir = self.active_dir().await;
        let exe_name = if cfg!(windows) { "bedrock_server.exe" } else { "bedrock_server" };
        let exe = dir.join(exe_name);
        if !exe.is_file() { return Err(format!("Bedrock binary not found at {}", exe.display())); }

        *self.stop_requested.write().await = false;
        *self.running.write().await = true;
        *self.ready.write().await = false;
        self.players.write().await.clear();
        self.push_log(format!("[BedrockForge] Starting {} in {}...", exe_name, dir.display())).await;

        let mut cmd = Command::new(&exe);
        cmd.current_dir(&dir).env("LD_LIBRARY_PATH", ".").stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::piped());
        let mut child = cmd.spawn().map_err(|e| {
            let st = self.clone();
            tokio::spawn(async move { *st.running.write().await = false; });
            format!("Failed to spawn server: {e}")
        })?;

        *self.stdin_tx.lock().await = child.stdin.take();
        let stdout = child.stdout.take();
        let stderr = child.stderr.take();
        *self.child.lock().await = Some(child);

        if let Some(out) = stdout {
            let st = self.clone();
            tokio::spawn(async move {
                let mut lines = BufReader::new(out).lines();
                while let Ok(Some(line)) = lines.next_line().await {
                    if line.contains("Server started.") { *st.ready.write().await = true; }
                    if let Some(rest) = line.split("Player connected: ").nth(1) {
                        if let Some(name) = rest.split(',').next() {
                            let n = name.trim().to_string();
                            let mut pl = st.players.write().await;
                            if !pl.contains(&n) { pl.push(n); }
                        }
                    } else if let Some(rest) = line.split("Player disconnected: ").nth(1) {
                        if let Some(name) = rest.split(',').next() {
                            let n = name.trim();
                            st.players.write().await.retain(|p| p != n);
                        }
                    }
                    st.push_log(line).await;
                }
            });
        }

        if let Some(err) = stderr {
            let st = self.clone();
            tokio::spawn(async move {
                let mut lines = BufReader::new(err).lines();
                while let Ok(Some(line)) = lines.next_line().await {
                    st.push_log(format!("[STDERR] {line}")).await;
                }
            });
        }

        let st = self.clone();
        tokio::spawn(async move {
            loop {
                sleep(Duration::from_millis(500)).await;
                let exited = {
                    let mut cg = st.child.lock().await;
                    if let Some(c) = cg.as_mut() {
                        match c.try_wait() { Ok(Some(s)) => { *cg = None; Some(s) } _ => None }
                    } else { break; }
                };
                if let Some(status) = exited {
                    *st.stdin_tx.lock().await = None;
                    *st.running.write().await = false;
                    *st.ready.write().await = false;
                    st.players.write().await.clear();
                    st.push_log(format!("[BedrockForge] Server exited ({status})")).await;
                    if !*st.stop_requested.read().await && st.cfg.read().await.watchdog {
                        st.push_log("[Watchdog] Unexpected exit — restarting in 3s...").await;
                        sleep(Duration::from_secs(3)).await;
                        let _ = Box::pin(st.start_server()).await;
                    }
                    break;
                }
            }
        });
        Ok(())
        })
    }

    pub async fn stop_server(&self) -> Result<(), String> {
        *self.stop_requested.write().await = true;
        if *self.running.read().await {
            let _ = self.send_cmd("stop").await;
            self.push_log("[BedrockForge] Sent graceful stop command...").await;
            for _ in 0..30 {
                sleep(Duration::from_millis(300)).await;
                if !*self.running.read().await { return Ok(()); }
            }
            if let Some(mut c) = self.child.lock().await.take() { let _ = c.kill().await; }
            *self.running.write().await = false;
            *self.ready.write().await = false;
        }
        Ok(())
    }

    pub async fn status(&self) -> StatusSnapshot {
        let mut sys = System::new_all();
        sys.refresh_all();
        let disks = Disks::new_with_refreshed_list();
        let disk_free_gb = disks.iter().map(|d| d.available_space() / 1_073_741_824).max().unwrap_or(0);
        StatusSnapshot {
            running: *self.running.read().await,
            ready: *self.ready.read().await,
            instance: self.current_instance.read().await.clone(),
            players: self.players.read().await.clone(),
            cpu_pct: sys.global_cpu_usage(),
            ram_used_mb: sys.used_memory() / 1_048_576,
            ram_total_mb: sys.total_memory() / 1_048_576,
            disk_free_gb,
        }
    }
}
