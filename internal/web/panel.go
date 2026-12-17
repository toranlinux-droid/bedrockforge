package web

import (
	"crypto/rand"
	"crypto/subtle"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"net"
	"net/http"
	"strings"
	"sync"
	"time"

	"github.com/toranlinux-droid/bedrockforge/internal/server"
)

const (
	sessionCookie = "bf_session"
	sessionAge    = 12 * time.Hour
)

var weakPINs = map[string]bool{
	"": true, "1234": true, "123456": true, "000000": true, "111111": true,
	"0000": true, "password": true, "admin": true,
}

type loginFailure struct {
	count int
	until time.Time
}

type Panel struct {
	core *server.Core
	pin  string

	mu       sync.Mutex
	sessions map[string]time.Time
	failures map[string]loginFailure
}

func New(core *server.Core, pin string) (*Panel, error) {
	if pin == "" {
		return nil, errors.New("BEDROCKFORGE_PIN must be set")
	}
	return &Panel{
		core:     core,
		pin:      pin,
		sessions: make(map[string]time.Time),
		failures: make(map[string]loginFailure),
	}, nil
}

func (p *Panel) Handler() http.Handler {
	mux := http.NewServeMux()
	mux.HandleFunc("/", p.index)
	mux.HandleFunc("/login", p.login)
	mux.HandleFunc("/api/status", p.status)
	mux.HandleFunc("/api/log", p.log)
	mux.HandleFunc("/api/config", p.config)
	mux.HandleFunc("/api/allowlist", p.allowlist)
	mux.HandleFunc("/api/engine", p.engine)
	mux.HandleFunc("/api/cmd", p.command)
	mux.HandleFunc("/api/start", p.start)
	mux.HandleFunc("/api/stop", p.stop)
	mux.HandleFunc("/api/backups", p.backups)
	mux.HandleFunc("/api/backup", p.createBackup)
	mux.HandleFunc("/api/restore", p.restoreBackup)
	mux.HandleFunc("/api/delete-backup", p.deleteBackup)
	mux.HandleFunc("/api/logout", p.logout)
	return securityHeaders(mux)
}

func (p *Panel) index(w http.ResponseWriter, r *http.Request) {
	if r.URL.Path != "/" || r.Method != http.MethodGet {
		http.NotFound(w, r)
		return
	}
	if p.authorized(r) {
		w.Header().Set("Content-Type", "text/html; charset=utf-8")
		_, _ = w.Write([]byte(panelHTML))
		return
	}
	w.Header().Set("Content-Type", "text/html; charset=utf-8")
	_, _ = w.Write([]byte(loginHTML))
}

func (p *Panel) login(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodPost {
		http.Error(w, "method not allowed", http.StatusMethodNotAllowed)
		return
	}
	r.Body = http.MaxBytesReader(w, r.Body, 1024)
	if err := r.ParseForm(); err != nil {
		http.Error(w, "invalid form", http.StatusBadRequest)
		return
	}
	ip, _, _ := net.SplitHostPort(r.RemoteAddr)
	now := time.Now()
	p.mu.Lock()
	failure := p.failures[ip]
	if failure.until.After(now) {
		p.mu.Unlock()
		http.Error(w, "too many attempts; wait a minute", http.StatusTooManyRequests)
		return
	}
	p.mu.Unlock()

	provided := []byte(r.FormValue("pin"))
	expected := []byte(p.pin)
	if len(provided) != len(expected) || subtle.ConstantTimeCompare(provided, expected) != 1 {
		p.mu.Lock()
		failure = p.failures[ip]
		failure.count++
		if failure.count >= 5 {
			failure.until = now.Add(time.Minute)
			failure.count = 0
		}
		p.failures[ip] = failure
		p.mu.Unlock()
		http.Error(w, "wrong PIN", http.StatusUnauthorized)
		return
	}

	token, err := randomToken()
	if err != nil {
		http.Error(w, "could not create session", http.StatusInternalServerError)
		return
	}
	p.mu.Lock()
	for key, expires := range p.sessions {
		if !expires.After(now) {
			delete(p.sessions, key)
		}
	}
	p.sessions[token] = now.Add(sessionAge)
	delete(p.failures, ip)
	p.mu.Unlock()
	http.SetCookie(w, &http.Cookie{
		Name: sessionCookie, Value: token, Path: "/", HttpOnly: true,
		SameSite: http.SameSiteStrictMode, MaxAge: int(sessionAge.Seconds()),
	})
	http.Redirect(w, r, "/", http.StatusSeeOther)
}

func (p *Panel) status(w http.ResponseWriter, r *http.Request) {
	if !p.apiAuthorized(w, r) {
		return
	}
	writeJSON(w, http.StatusOK, p.core.Snapshot())
}

func (p *Panel) log(w http.ResponseWriter, r *http.Request) {
	if !p.apiAuthorized(w, r) {
		return
	}
	writeJSON(w, http.StatusOK, map[string][]string{"lines": p.core.LogLines()})
}

func (p *Panel) config(w http.ResponseWriter, r *http.Request) {
	if !p.apiAuthorized(w, r) {
		return
	}
	switch r.Method {
	case http.MethodGet:
		writeJSON(w, http.StatusOK, map[string]map[string]string{"properties": p.core.Properties()})
	case http.MethodPost:
		var body struct {
			Properties map[string]string `json:"properties"`
		}
		if err := decodeBody(w, r, &body); err != nil {
			http.Error(w, "invalid request body", http.StatusBadRequest)
			return
		}
		if err := p.core.SetProperties(body.Properties); err != nil {
			writeJSON(w, http.StatusBadRequest, map[string]string{"error": err.Error()})
			return
		}
		writeJSON(w, http.StatusOK, map[string]bool{"ok": true})
	default:
		http.Error(w, "method not allowed", http.StatusMethodNotAllowed)
	}
}

func (p *Panel) allowlist(w http.ResponseWriter, r *http.Request) {
	if !p.apiAuthorized(w, r) {
		return
	}
	switch r.Method {
	case http.MethodGet:
		entries, err := p.core.ListAllowlist()
		if err != nil {
			writeJSON(w, http.StatusInternalServerError, map[string]string{"error": err.Error()})
			return
		}
		writeJSON(w, http.StatusOK, map[string][]server.AllowlistEntry{"players": entries})
	case http.MethodPost:
		var body struct {
			Action string `json:"action"`
			Name   string `json:"name"`
		}
		if err := decodeBody(w, r, &body); err != nil {
			http.Error(w, "invalid request body", http.StatusBadRequest)
			return
		}
		if err := p.core.ChangeAllowlist(body.Name, body.Action); err != nil {
			writeJSON(w, http.StatusBadRequest, map[string]string{"error": err.Error()})
			return
		}
		writeJSON(w, http.StatusOK, map[string]bool{"ok": true})
	default:
		http.Error(w, "method not allowed", http.StatusMethodNotAllowed)
	}
}

func (p *Panel) engine(w http.ResponseWriter, r *http.Request) {
	if !p.apiAuthorized(w, r) {
		return
	}
	if r.Method != http.MethodPost {
		http.Error(w, "method not allowed", http.StatusMethodNotAllowed)
		return
	}
	var body struct {
		Action string `json:"action"`
	}
	if err := decodeBody(w, r, &body); err != nil {
		http.Error(w, "invalid request body", http.StatusBadRequest)
		return
	}
	var err error
	switch body.Action {
	case "install":
		err = p.core.InstallEngine(r.Context())
	case "update":
		err = p.core.UpdateEngine(r.Context())
	default:
		http.Error(w, "action must be install or update", http.StatusBadRequest)
		return
	}
	if err != nil {
		writeJSON(w, http.StatusConflict, map[string]string{"error": err.Error()})
		return
	}
	writeJSON(w, http.StatusOK, map[string]bool{"ok": true})
}

func (p *Panel) command(w http.ResponseWriter, r *http.Request) {
	if !p.apiAuthorized(w, r) {
		return
	}
	if r.Method != http.MethodPost {
		http.Error(w, "method not allowed", http.StatusMethodNotAllowed)
		return
	}
	var body struct {
		Command string `json:"cmd"`
	}
	if err := decodeBody(w, r, &body); err != nil {
		http.Error(w, "invalid request body", http.StatusBadRequest)
		return
	}
	if err := p.core.Send(body.Command); err != nil {
		writeJSON(w, http.StatusConflict, map[string]string{"error": err.Error()})
		return
	}
	writeJSON(w, http.StatusOK, map[string]bool{"ok": true})
}

func (p *Panel) start(w http.ResponseWriter, r *http.Request) {
	if !p.apiAuthorized(w, r) {
		return
	}
	if r.Method != http.MethodPost {
		http.Error(w, "method not allowed", http.StatusMethodNotAllowed)
		return
	}
	if err := p.core.Start(); err != nil {
		writeJSON(w, http.StatusConflict, map[string]string{"error": err.Error()})
		return
	}
	writeJSON(w, http.StatusOK, map[string]bool{"ok": true})
}

func (p *Panel) stop(w http.ResponseWriter, r *http.Request) {
	if !p.apiAuthorized(w, r) {
		return
	}
	if r.Method != http.MethodPost {
		http.Error(w, "method not allowed", http.StatusMethodNotAllowed)
		return
	}
	if err := p.core.Stop(); err != nil {
		writeJSON(w, http.StatusConflict, map[string]string{"error": err.Error()})
		return
	}
	writeJSON(w, http.StatusOK, map[string]bool{"ok": true})
}

func (p *Panel) backups(w http.ResponseWriter, r *http.Request) {
	if !p.apiAuthorized(w, r) {
		return
	}
	if r.Method != http.MethodGet {
		http.Error(w, "method not allowed", http.StatusMethodNotAllowed)
		return
	}
	backups, err := p.core.ListBackups()
	if err != nil {
		writeJSON(w, http.StatusInternalServerError, map[string]string{"error": err.Error()})
		return
	}
	writeJSON(w, http.StatusOK, map[string][]server.BackupInfo{"files": backups})
}

func (p *Panel) createBackup(w http.ResponseWriter, r *http.Request) {
	if !p.apiAuthorized(w, r) {
		return
	}
	if r.Method != http.MethodPost {
		http.Error(w, "method not allowed", http.StatusMethodNotAllowed)
		return
	}
	backup, err := p.core.CreateBackup()
	if err != nil {
		writeJSON(w, http.StatusConflict, map[string]string{"error": err.Error()})
		return
	}
	writeJSON(w, http.StatusCreated, backup)
}

func (p *Panel) restoreBackup(w http.ResponseWriter, r *http.Request) {
	if !p.apiAuthorized(w, r) {
		return
	}
	if r.Method != http.MethodPost {
		http.Error(w, "method not allowed", http.StatusMethodNotAllowed)
		return
	}
	var body struct {
		Name string `json:"name"`
	}
	if err := decodeBody(w, r, &body); err != nil {
		http.Error(w, "invalid request body", http.StatusBadRequest)
		return
	}
	if err := p.core.RestoreBackup(body.Name); err != nil {
		writeJSON(w, http.StatusConflict, map[string]string{"error": err.Error()})
		return
	}
	writeJSON(w, http.StatusOK, map[string]bool{"ok": true})
}

func (p *Panel) deleteBackup(w http.ResponseWriter, r *http.Request) {
	if !p.apiAuthorized(w, r) {
		return
	}
	if r.Method != http.MethodPost {
		http.Error(w, "method not allowed", http.StatusMethodNotAllowed)
		return
	}
	var body struct {
		Name string `json:"name"`
	}
	if err := decodeBody(w, r, &body); err != nil {
		http.Error(w, "invalid request body", http.StatusBadRequest)
		return
	}
	if err := p.core.DeleteBackup(body.Name); err != nil {
		writeJSON(w, http.StatusConflict, map[string]string{"error": err.Error()})
		return
	}
	writeJSON(w, http.StatusOK, map[string]bool{"ok": true})
}

func (p *Panel) logout(w http.ResponseWriter, r *http.Request) {
	if !p.apiAuthorized(w, r) {
		return
	}
	if r.Method != http.MethodPost {
		http.Error(w, "method not allowed", http.StatusMethodNotAllowed)
		return
	}
	if cookie, err := r.Cookie(sessionCookie); err == nil {
		p.mu.Lock()
		delete(p.sessions, cookie.Value)
		p.mu.Unlock()
	}
	http.SetCookie(w, &http.Cookie{
		Name: sessionCookie, Value: "", Path: "/", HttpOnly: true,
		SameSite: http.SameSiteStrictMode, MaxAge: -1,
	})
	writeJSON(w, http.StatusOK, map[string]bool{"ok": true})
}

func (p *Panel) apiAuthorized(w http.ResponseWriter, r *http.Request) bool {
	if r.Header.Get("X-BF") != "1" || !p.authorized(r) {
		http.Error(w, "unauthorized", http.StatusUnauthorized)
		return false
	}
	return true
}

func (p *Panel) authorized(r *http.Request) bool {
	cookie, err := r.Cookie(sessionCookie)
	if err != nil {
		return false
	}
	p.mu.Lock()
	defer p.mu.Unlock()
	expires, ok := p.sessions[cookie.Value]
	if !ok || !expires.After(time.Now()) {
		delete(p.sessions, cookie.Value)
		return false
	}
	return true
}

func securityHeaders(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Cache-Control", "no-store")
		w.Header().Set("X-Content-Type-Options", "nosniff")
		w.Header().Set("X-Frame-Options", "DENY")
		w.Header().Set("Content-Security-Policy", "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; form-action 'self'")
		next.ServeHTTP(w, r)
	})
}

func decodeBody(w http.ResponseWriter, r *http.Request, dst any) error {
	r.Body = http.MaxBytesReader(w, r.Body, 4096)
	defer r.Body.Close()
	return json.NewDecoder(r.Body).Decode(dst)
}

func writeJSON(w http.ResponseWriter, code int, value any) {
	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	w.WriteHeader(code)
	_ = json.NewEncoder(w).Encode(value)
}

func randomToken() (string, error) {
	var data [32]byte
	if _, err := rand.Read(data[:]); err != nil {
		return "", err
	}
	return hex.EncodeToString(data[:]), nil
}

func Address(host string, port int) string {
	return net.JoinHostPort(host, fmt.Sprint(port))
}

func IsWeakPIN(pin string) bool {
	lower := strings.ToLower(pin)
	return len(pin) < 6 || weakPINs[lower] || strings.HasPrefix(lower, "change")
}

var loginHTML = `<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>BedrockForge</title>
<style>body{background:#0a0c10;color:#e2e8f0;font:16px system-ui;display:grid;place-items:center;height:100vh;margin:0}form{background:#0d0f14;border:1px solid #1e2433;border-radius:16px;padding:28px;width:280px}h1{font-size:18px;color:#00f5d4}input,button{width:100%;box-sizing:border-box;padding:10px;border-radius:10px;border:1px solid #1e2433;background:#050507;color:#e2e8f0;margin-top:8px}button{background:#00f5d4;color:#050507;font-weight:700}</style>
<form method=post action=/login><h1>BedrockForge Go</h1><input name=pin type=password placeholder=PIN autofocus autocomplete=current-password><button>Unlock</button></form>`

var panelHTML = `<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>BedrockForge Go</title>
<style>
:root{color-scheme:dark;font:14px system-ui,sans-serif;background:#0a0c10;color:#e2e8f0}
*{box-sizing:border-box}body{max-width:1000px;margin:0 auto;padding:18px}
header,.card{background:#0d0f14;border:1px solid #1e2433;border-radius:16px;padding:16px;margin-bottom:14px}
header{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap}
h1{font-size:18px;color:#00f5d4;margin:0}h2{font-size:12px;letter-spacing:1px;text-transform:uppercase;color:#00f5d4;margin:0 0 12px}
.row{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
button,input{font:inherit;padding:9px 13px;border-radius:10px;border:1px solid #1e2433;background:#161922;color:#e2e8f0}
button{cursor:pointer}button:hover{filter:brightness(1.2)}.green{background:#15803d}.red{background:#be123c}.blue{background:#0369a1}
#state{font-weight:700}#message{min-height:20px;color:#fbbf24;margin-top:8px}
#players{color:#94a3b8;margin-top:10px}
#allowlist{margin-top:10px;color:#94a3b8}.setting{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:10px;margin:12px 0}
.setting label{display:grid;gap:4px;color:#94a3b8;font-size:12px}.setting input,.setting select{width:100%}
#log{height:48vh;min-height:240px;overflow:auto;white-space:pre-wrap;overflow-wrap:anywhere;background:#050507;border:1px solid #1e2433;border-radius:12px;padding:12px;font:12px ui-monospace,monospace;margin:10px 0}
#cmd{flex:1;min-width:220px;background:#050507}
@media(max-width:600px){body{padding:10px}#log{height:50vh}}
</style>
<body>
<header><div><h1>BEDROCKFORGE · GO</h1><div id="state">Checking server…</div></div>
<div class="row"><button id="start-button" class="green" onclick="act('start')">Start</button><button class="red" onclick="act('stop')">Stop</button><button onclick="act('logout')">Log out</button></div></header>
<section class="card"><h2>Quick actions</h2><div class="row">
<button onclick="sendCommand('time set day')">Day</button><button onclick="sendCommand('weather clear')">Clear weather</button>
<button onclick="sendCommand('list')">List players</button><button onclick="sendCommand('gamerule keepinventory true')">Keep inventory</button>
</div><div id="players">Players: —</div><div id="message" role="status"></div></section>
<section class="card"><h2>Bedrock server engine</h2><div class="row"><button id="engine-button" class="blue" onclick="engineAction()">Install engine</button><span id="engine-note">Download the latest official Bedrock server package.</span></div></section>
<section class="card"><h2>World backups</h2><div class="row"><button class="blue" onclick="createBackup()">Create backup</button><span id="backup-note">Stop the server before creating or restoring a backup.</span></div><div id="backups"></div></section>
<section class="card"><h2>Server settings</h2><div class="setting">
<label>Server name<input id="server-name"></label><label>Port<input id="server-port" type="number" min="1" max="65535"></label>
<label>Max players<input id="max-players" type="number" min="1" max="1000"></label><label>View distance<input id="view-distance" type="number" min="5" max="64"></label>
<label>Tick distance<input id="tick-distance" type="number" min="4" max="12"></label><label>World seed<input id="level-seed"></label>
<label>Game mode<select id="gamemode"><option>survival</option><option>creative</option><option>adventure</option></select></label>
<label>Difficulty<select id="difficulty"><option>peaceful</option><option>easy</option><option>normal</option><option>hard</option></select></label>
<label>World type<select id="level-type"><option>DEFAULT</option><option>FLAT</option><option>LEGACY</option></select></label>
<label>Online mode<select id="online-mode"><option value="true">Enabled</option><option value="false">Disabled</option></select></label>
<label>Allowlist required<select id="allow-list"><option value="true">Enabled</option><option value="false">Disabled</option></select></label>
<label>Allow cheats<select id="allow-cheats"><option value="true">Enabled</option><option value="false">Disabled</option></select></label></div>
<div class="row"><button class="blue" onclick="saveConfig()">Save settings</button><span>Changes may need a server restart.</span></div></section>
<section class="card"><h2>Allowlist</h2><div class="row"><input id="allow-name" placeholder="Player gamertag"><button class="green" onclick="changeAllowlist('add')">Add</button><button class="red" onclick="changeAllowlist('remove')">Remove</button></div><div id="allowlist"></div></section>
<section class="card"><h2>Server console</h2><div id="log" aria-live="polite"></div>
<div class="row"><input id="cmd" placeholder="Enter a server command…" autocomplete="off"><button class="blue" onclick="send()">Send</button></div></section>
<script>
const headers={'X-BF':'1','Content-Type':'application/json'};
const state=document.getElementById('state'),logView=document.getElementById('log'),message=document.getElementById('message');
let engineInstalled=false,engineBusy=false,serverRunning=false;
async function api(path,body){const response=await fetch(path,body?{method:'POST',headers,body:JSON.stringify(body)}:{headers:{'X-BF':'1'}});
if(response.status===401){location.reload();return null}const data=await response.json();if(!response.ok)throw Error(data.error||'Request failed');return data}
async function act(action){try{await api('/api/'+action,{});message.textContent=action==='logout'?'Logged out':'Request sent';if(action==='logout')location.reload()}catch(error){message.textContent=error.message}}
async function engineAction(){const action=engineInstalled?'update':'install';if(action==='update'&&!confirm('Back up worlds and update the Bedrock server? The server must be stopped.'))return;
const button=document.getElementById('engine-button');engineBusy=true;button.disabled=true;message.textContent='Downloading and installing the Bedrock server…';
try{await api('/api/engine',{action});message.textContent='Bedrock server '+(action==='install'?'installed':'updated');await loadConfig();await tick()}
catch(error){message.textContent=error.message}finally{engineBusy=false;button.disabled=engineInstalled&&serverRunning}}
async function sendCommand(command){try{await api('/api/cmd',{cmd:command});message.textContent='Command sent'}catch(error){message.textContent=error.message}}
async function send(){const input=document.getElementById('cmd');if(input.value.trim()){await sendCommand(input.value);input.value=''}}
function sizeText(size){return size>=1048576?(size/1048576).toFixed(1)+' MB':Math.max(1,Math.floor(size/1024))+' KB'}
async function loadBackups(){try{const data=await api('/api/backups');if(!data)return;const list=document.getElementById('backups');list.replaceChildren();if(!data.files.length){list.textContent='No backups yet.';return}
for(const backup of data.files){const row=document.createElement('div');row.className='row';row.style.marginTop='8px';const title=document.createElement('span');title.textContent=backup.name+' ('+sizeText(backup.size)+')';row.append(title);
const restore=document.createElement('button');restore.textContent='Restore';restore.onclick=()=>restoreBackup(backup.name);row.append(restore);
const remove=document.createElement('button');remove.textContent='Delete';remove.onclick=()=>deleteBackup(backup.name);row.append(remove);list.append(row)}}catch(error){message.textContent=error.message}}
async function createBackup(){try{const backup=await api('/api/backup',{});message.textContent='Created '+backup.name;await loadBackups()}catch(error){message.textContent=error.message}}
async function restoreBackup(name){if(!confirm('Replace the current world with '+name+'? The current world will be kept.'))return;try{await api('/api/restore',{name});message.textContent='World restored';await loadBackups()}catch(error){message.textContent=error.message}}
async function deleteBackup(name){if(!confirm('Delete backup '+name+'?'))return;try{await api('/api/delete-backup',{name});message.textContent='Backup deleted';await loadBackups()}catch(error){message.textContent=error.message}}
const propertyFields=['server-name','server-port','max-players','view-distance','tick-distance','level-seed','gamemode','difficulty','level-type','online-mode','allow-list','allow-cheats'];
async function loadConfig(){try{const data=await api('/api/config');if(!data)return;for(const key of propertyFields)document.getElementById(key).value=data.properties[key]||''}catch(error){message.textContent=error.message}}
async function saveConfig(){const properties={};for(const key of propertyFields)properties[key]=document.getElementById(key).value;try{await api('/api/config',{properties});message.textContent='Settings saved';await loadConfig()}catch(error){message.textContent=error.message}}
async function loadAllowlist(){try{const data=await api('/api/allowlist');if(!data)return;const list=document.getElementById('allowlist');list.replaceChildren();if(!data.players.length){list.textContent='No players on the allowlist.';return}for(const player of data.players){const row=document.createElement('div');row.textContent=player.name;list.append(row)}}catch(error){message.textContent=error.message}}
async function changeAllowlist(action){const input=document.getElementById('allow-name');if(!input.value.trim())return;try{await api('/api/allowlist',{action,name:input.value.trim()});message.textContent='Allowlist updated';input.value='';await loadAllowlist()}catch(error){message.textContent=error.message}}
async function tick(){try{const status=await api('/api/status');if(status){engineInstalled=status.engineInstalled;serverRunning=status.running;state.textContent=!engineInstalled?'● ENGINE NOT INSTALLED':(status.ready?'● ONLINE':status.running?'● STARTING':'● OFFLINE')+' · '+(status.version||'Bedrock')+' · '+status.players.length+' players';
document.getElementById('players').textContent='Players: '+(status.players.join(', ')||'none');document.getElementById('start-button').disabled=!engineInstalled||serverRunning;
const engineButton=document.getElementById('engine-button');engineButton.textContent=engineInstalled?'Update engine':'Install engine';engineButton.disabled=engineBusy||(engineInstalled&&serverRunning);
document.getElementById('engine-note').textContent=engineInstalled?(serverRunning?'Stop the server before updating.':'Worlds are backed up before an engine update.'):'Download the latest official Bedrock server package.'}
const data=await api('/api/log');if(data){const stick=logView.scrollTop+logView.clientHeight>=logView.scrollHeight-24;logView.replaceChildren();for(const line of data.lines)logView.append(document.createTextNode(line+'\n'));if(stick)logView.scrollTop=logView.scrollHeight}}catch(error){message.textContent=error.message}}
document.getElementById('cmd').addEventListener('keydown',event=>{if(event.key==='Enter')send()});tick();loadBackups();loadConfig();loadAllowlist();setInterval(tick,2000);setInterval(loadBackups,10000);
</script></body></html>`
