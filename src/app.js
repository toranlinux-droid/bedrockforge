const THEMES = {
  "Cyber Teal": ["#050507","#0a0c10","#0d0f14","#00f5d4","#1e2433"],
  "Emerald Creeper": ["#040806","#08120c","#0c1a12","#10b981","#1b3326"],
  "Amethyst Purple": ["#07050a","#0e0a14","#140f1d","#a855f7","#291d3a"],
  "Crimson Nether": ["#090405","#14080a","#1c0c10","#f43f5e","#381820"],
  "Gold Bastion": ["#080704","#120f08","#1a160c","#f59e0b","#362d18"]
};
const LANGS = {
  EN: ["Console","Sliders","Discord","Access","Backups","Add-Ons","World","Config","Files"],
  NO: ["Konsoll","Brytere","Discord","Tilgang","Backups","Mods","Verden","Konfig","Filer"],
  ES: ["Consola","Controles","Discord","Acceso","Copias","Mods","Mundo","Ajustes","Archivos"],
  FR: ["Console","Réglages","Discord","Accès","Sauvegardes","Mods","Monde","Config","Fichiers"],
  DE: ["Konsole","Regler","Discord","Zugang","Backups","Mods","Welt","Config","Dateien"]
};
const UI_STR = {
  EN: ["Start","Stop","Online","Day","Clear","Save All","Players","SERVER AUTOMATION & PERFORMANCE","DISCORD WEBHOOK & REMOTE TERMINAL","PLAYER ACCESS & LIVE RADAR","WORLD SNAPSHOTS & BACKUPS","+ Create Backup","WORLD SEED, GAMEMODE & DIFFICULTY","SERVER PROPERTIES & SETTINGS","Save All Settings"],
  NO: ["Start","Stopp","Pålogget","Dag","Klart","Lagre","Spillere","AUTOMATISERING OG YTELSE","DISCORD WEBHOOK & !CMD TERMINAL","SPILLERTILGANG OG RADAR","VERDENSBACKUPS","+ Lag Backup","VERDENSFRØ OG SPILLMODUS","SERVERINNSTILLINGER","Lagre Alt"],
  ES: ["Iniciar","Parar","En línea","Día","Despejar","Guardar","Jugadores","AUTOMATIZACIÓN Y RENDIMIENTO","WEBHOOK DE DISCORD","ACCESO DE JUGADORES","COPIAS DE SEGURIDAD","+ Crear Copia","SEMILLA, MODO Y DIFICULTAD","PROPIEDADES DEL SERVIDOR","Guardar Todo"],
  FR: ["Démarrer","Arrêter","En ligne","Jour","Clair","Sauver","Joueurs","AUTOMATISATION","WEBHOOK DISCORD","ACCÈS JOUEURS","SAUVEGARDES","+ Créer Backup","GRAINE ET MODE","PROPRIÉTÉS DU SERVEUR","Tout Sauver"],
  DE: ["Starten","Stopp","Online","Tag","Klar","Speichern","Spieler","SERVER-AUTOMATION","DISCORD-WEBHOOK","SPIELERZUGRIFF","WELT-BACKUPS","+ Backup erstellen","WELT-SEED & MODUS","SERVER-EIGENSCHAFTEN","Alle Speichern"]
};
let since = 0, fCwd = "", fEdit = "", fPg = 0;

async function api(p, b) {
  const r = await fetch(p, b ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(b) } : {});
  return r.json();
}

document.querySelectorAll(".nav").forEach(el => {
  el.onclick = () => {
    document.querySelectorAll(".nav,.card").forEach(x => x.classList.remove("act"));
    el.classList.add("act");
    document.getElementById("navInd").style.top = (74 + Number(el.dataset.i) * 34) + "px";
    const pg = el.dataset.pg;
    document.getElementById("pg-" + pg).classList.add("act");
    if (pg === "bak") loadBaks();
    if (pg === "fil") fNav(fCwd, 0);
    if (pg === "add") loadMods();
    if (pg === "cfg" || pg === "sl" || pg === "wld") loadProps();
  };
});

function setTheme(t) {
  const c = THEMES[t] || THEMES["Cyber Teal"];
  const r = document.documentElement.style;
  r.setProperty("--bg", c[0]); r.setProperty("--side", c[1]); r.setProperty("--card", c[2]);
  r.setProperty("--acc", c[3]); r.setProperty("--brd", c[4]);
  saveCfg();
}

function setLang(l) {
  const L = LANGS[l] || LANGS.EN, U = UI_STR[l] || UI_STR.EN;
  document.querySelectorAll("[data-l]").forEach(e => e.textContent = L[e.dataset.l]);
  document.querySelectorAll("[data-u]").forEach(e => e.textContent = U[e.dataset.u]);
  saveCfg();
}

async function cmd(c) { await api("/api/cmd", { cmd: c }); }
async function sendCmd() { const i = document.getElementById("cmdIn"); if (i.value) { await cmd(i.value); i.value = ""; } }
async function askCmd(p, c) { const v = prompt(p); if (v) await cmd(c + ' "' + v.replace(/"/g, "") + '"'); }
async function askTp() { const v = prompt("Coordinates (X Y Z):"); if (v) await cmd("tp @a " + v); }
function copyTxt(s) { if (s) navigator.clipboard.writeText(s); }
async function setProp(k, v) { await api("/api/props", { [k]: String(v) }); }
async function setMode(m) { await setProp("gamemode", m); await cmd("defaultgamemode " + m); }
async function setDiff(d) { await setProp("difficulty", d); await cmd("difficulty " + d); }

async function loadProps() {
  const p = await api("/api/props");
  document.getElementById("c-wl").checked = (p["allow-list"] || "").toLowerCase() === "true";
  document.getElementById("c-xm").checked = (p["online-mode"] || "true").toLowerCase() !== "false";
  document.getElementById("s-mp").value = p["max-players"] || 10;
  document.getElementById("mp-v").textContent = p["max-players"] || 10;
  document.getElementById("s-vd").value = p["view-distance"] || 16;
  document.getElementById("vd-v").textContent = p["view-distance"] || 16;
  document.getElementById("w-seed").value = p["level-seed"] || "";
  const ks = [["server-name","Server Name"],["server-port","IPv4 Port"],["server-portv6","IPv6 Port"],["tick-distance","Tick Distance (4-12)"],["max-threads","Server Threads"],["compression-threshold","Compression Bytes"]];
  document.getElementById("cfgGrid").innerHTML = ks.map(([k, l]) => '<div><div style="font-size:11px;color:#94a3b8;font-weight:700;margin-bottom:3px">' + l + '</div><input class="inp" style="width:100%" data-pk="' + k + '" value="' + (p[k] || "") + '"></div>').join("");
  const rls = [["pvp","Player vs Player (PvP)"],["keepinventory","Keep Inventory"],["mobgriefing","Mob Griefing"],["dofiretick","Fire Spread"],["naturalregeneration","Natural Regen"],["showcoordinates","Show Coordinates"],["dodaylightcycle","Daylight Cycle"],["doweathercycle","Weather Cycle"],["domobspawning","Spawn Hostile Mobs"],["commandblocksenabled","Enable Command Blocks"]];
  document.getElementById("ruleGrid").innerHTML = rls.map(([k, l]) => '<div class="sw-row"><span>' + l + '</span><label class="sw"><input type="checkbox" checked onchange="cmd(\'gamerule ' + k + ' \' + this.checked)"><span></span></label></div>').join("");
}

async function saveAllProps() {
  const o = {};
  document.querySelectorAll("[data-pk]").forEach(i => o[i.dataset.pk] = i.value);
  await api("/api/props", o);
  alert("Saved server.properties");
}

async function saveCfg() {
  await api("/api/cfg", {
    watchdog: document.getElementById("c-wd").checked,
    lan_broadcast: document.getElementById("c-lan").checked,
    discord_webhook: document.getElementById("d-hook").value,
    discord_token: document.getElementById("d-tok").value,
    discord_channel: document.getElementById("d-chan").value,
    discord_admins: document.getElementById("d-adm").value,
    theme: document.getElementById("themeSel").value,
    lang: document.getElementById("langSel").value
  });
}

async function switchInst(name) {
  await api("/api/instance", { name });
  since = 0;
  document.getElementById("log").textContent = "";
  loadProps();
  fNav("", 0);
}

async function loadBaks() {
  const d = await api("/api/backups");
  document.getElementById("bakList").innerHTML = d.length ? d.map(b => '<div class="bak-row"><span>' + b.name + ' (' + (b.size / 1048576).toFixed(1) + ' MB)</span><div class="row"><a class="btn b" style="text-decoration:none" href="/api/backups/dl?file=' + encodeURIComponent(b.name) + '">Download</a><button class="btn r" onclick="delBak(\'' + b.name + '\')">Delete</button></div></div>').join("") : '<div style="color:#64748b;text-align:center;padding:30px">No backups yet — click + Create Backup above.</div>';
}

async function mkBak() { const r = await api("/api/backups/create", {}); alert(r.message || r.error); loadBaks(); }
async function delBak(file) { if (!confirm("Delete " + file + "?")) return; await api("/api/backups/delete", { file }); loadBaks(); }
async function updEngine() { if (!confirm("Stop server and update Bedrock engine?")) return; const r = await api("/api/engine/update", {}); alert(r.message || r.error); }

async function loadMods() {
  const m = await api("/api/mods");
  document.getElementById("modGrid").innerHTML = m.map(x => '<button class="btn ' + (x.installed ? "g" : "") + '" style="padding:10px" onclick="instMod(\'' + x.folder + '\')">' + (x.installed ? "✓ " + x.label + " (reinstall)" : "Install " + x.label) + '</button>').join("");
}

async function instMod(folder) { const r = await api("/api/mods/install", { folder }); alert(r.message || r.error); loadMods(); }

async function fNav(p, pg = 0) {
  fCwd = p || ""; fPg = pg;
  const d = await api("/api/files/list?path=" + encodeURIComponent(fCwd));
  if (d.error) return;
  const all = d.entries, per = 9, maxP = Math.max(0, Math.ceil(all.length / per) - 1);
  fPg = Math.min(fPg, maxP);
  document.getElementById("fcwd").textContent = "/" + d.cwd + " (" + all.length + " items, p." + (fPg + 1) + "/" + (maxP + 1) + ")";
  const slice = all.slice(fPg * per, (fPg + 1) * per);
  let html = slice.length ? slice.map(e => {
    const q = e.rel.replace(/'/g, "\\'");
    const sz = e.is_dir ? "DIR" : Math.max(1, Math.round(e.size / 1024)) + " KB";
    const act = e.is_dir ? '<button class="btn b" onclick="fNav(\'' + q + '\',0)">Open</button>' : '<button class="btn g" onclick="fOpen(\'' + q + '\')">Edit</button>';
    return '<div class="bak-row"><span>' + (e.is_dir ? "📁" : "📄") + ' <b>' + e.name + '</b> (' + sz + ')</span><div class="row">' + act + '<button class="btn" style="background:#334155" onclick="fRen(\'' + q + '\',\'' + e.name + '\')">Rename</button><button class="btn r" onclick="fDel(\'' + q + '\')">Del</button></div></div>';
  }).join("") : '<div style="color:#64748b;padding:24px">Empty directory.</div>';
  if (all.length > per) {
    html += '<div class="row" style="justify-content:space-between;margin-top:8px">' + (fPg > 0 ? '<button class="btn" onclick="fNav(fCwd,fPg-1)">◀ Prev</button>' : "<span></span>") + (fPg < maxP ? '<button class="btn" onclick="fNav(fCwd,fPg+1)">Next ▶</button>' : "<span></span>") + '</div>';
  }
  document.getElementById("flist").innerHTML = html;
}

function fUp() { if (!fCwd) return; const a = fCwd.split("/"); a.pop(); fNav(a.join("/"), 0); }
async function fOpen(p) { const d = await api("/api/files/read?path=" + encodeURIComponent(p)); if (d.error) { alert(d.error); return; } fEdit = p; document.getElementById("mTitle").textContent = "/" + p; document.getElementById("mTxt").value = d.content; document.getElementById("modal").style.display = "flex"; }
async function fSave() { const d = await api("/api/files/write", { path: fEdit, content: document.getElementById("mTxt").value }); if (d.ok) { document.getElementById("modal").style.display = "none"; fNav(fCwd, fPg); } else alert(d.error); }
async function fNewFile() { const n = prompt("New file name:"); if (!n) return; const r = (fCwd ? fCwd + "/" : "") + n; const d = await api("/api/files/write", { path: r, content: "" }); if (d.ok) { fNav(fCwd, 0); fOpen(r); } }
async function fNewDir() { const n = prompt("New folder name:"); if (!n) return; const r = (fCwd ? fCwd + "/" : "") + n; const d = await api("/api/files/mkdir", { path: r }); if (d.ok) fNav(fCwd, 0); }
async function fRen(rel, oldN) { const n = prompt("New name:", oldN); if (!n || n === oldN) return; const nr = (fCwd ? fCwd + "/" : "") + n; await api("/api/files/rename", { old_rel: rel, new_rel: nr }); fNav(fCwd, fPg); }
async function fDel(p) { if (!confirm("Delete /" + p + "?")) return; await api("/api/files/delete", { path: p }); fNav(fCwd, fPg); }
async function fUpload(inp) { if (!inp.files.length) return; const fd = new FormData(); fd.append("cwd", fCwd); fd.append("file", inp.files[0]); await fetch("/api/files/upload", { method: "POST", body: fd }); inp.value = ""; fNav(fCwd, 0); }

async function init() {
  const init = await api("/api/init"), net = await api("/api/net");
  document.getElementById("lanIp").value = net.lan_ip;
  document.getElementById("instSel").innerHTML = init.instances.map(i => '<option ' + (i === init.cfg.instance ? "selected" : "") + '>' + i + '</option>').join("");
  document.getElementById("c-wd").checked = init.cfg.watchdog;
  document.getElementById("c-lan").checked = init.cfg.lan_broadcast;
  document.getElementById("d-hook").value = init.cfg.discord_webhook || "";
  document.getElementById("d-tok").value = init.cfg.discord_token || "";
  document.getElementById("d-chan").value = init.cfg.discord_channel || "";
  document.getElementById("d-adm").value = init.cfg.discord_admins || "";
  document.getElementById("themeSel").value = init.cfg.theme || "Cyber Teal";
  document.getElementById("langSel").value = init.cfg.lang || "EN";
  setTheme(init.cfg.theme); setLang(init.cfg.lang); loadProps();
}

async function tick() {
  const s = await api("/api/status");
  const st = document.getElementById("st");
  st.textContent = s.ready ? "● ONLINE" : s.running ? "● STARTING" : "● OFFLINE";
  st.style.color = s.ready ? "#22c55e" : s.running ? "#f59e0b" : "#f43f5e";
  document.getElementById("statPill").textContent = String(s.players.length);
  document.getElementById("telPill").textContent = "Host Telemetry: CPU " + s.cpu_pct.toFixed(0) + "%  |  RAM " + s.ram_used_mb + "/" + s.ram_total_mb + " MB  |  Disk Free " + s.disk_free_gb + " GB";
  const l = await api("/api/logs?since=" + since);
  if (l.lines.length) {
    const el = document.getElementById("log");
    for (const x of l.lines) el.appendChild(document.createTextNode(x[1] + "\n"));
    since = l.next;
    el.scrollTop = el.scrollHeight;
  }
}

init(); tick(); setInterval(tick, 1200);
