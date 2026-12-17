#!/usr/bin/env python3
"""BedrockForge v36.4 - control panel for Minecraft Bedrock Dedicated Server.

Desktop GUI (Tkinter), headless mode (--headless) and Docker share this one file.
See README.md for the change list.
"""
import os, sys, io, re, json, time, shutil, socket, struct, signal, secrets, hmac, queue, threading, subprocess, zipfile, tempfile
import urllib.request, urllib.error
from urllib.parse import unquote_plus
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

VERSION = "36.4"
HEADLESS = "--headless" in sys.argv

HAVE_TK = False
if not HEADLESS:
    try:
        import tkinter as tk
        from tkinter import messagebox, simpledialog, filedialog
        from PIL import Image, ImageDraw
        HAVE_TK = True
    except Exception:  # no Tk / Pillow installed: the GUI classes below are simply never used
        pass
if not HAVE_TK:
    class tk:  # placeholder so the widget classes can still be defined without Tk
        Canvas = object

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
HOME_DIR = os.environ.get("BEDROCKFORGE_HOME") or ROOT_DIR
SERVERS_DIR = os.environ.get("BEDROCKFORGE_SERVERS") or os.path.expanduser("~/bedrockforge_servers")
XBOX_DIR = os.environ.get("BEDROCKFORGE_XBOX_DIR") or os.path.expanduser("~/xbox")
CFG_PATH = os.path.join(HOME_DIR, "panel_config.json")
UA = f"BedrockForge/{VERSION} (+https://github.com/toranlinux-droid/bedrockforge)"
_CACHE = {}

# ----------------------------------------------------------------------------- config file
def load_pcfg():
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}

def save_pcfg(d):
    """Atomic, owner-only write (the file holds the Discord bot token and web PIN)."""
    try:
        tmp = CFG_PATH + ".tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(d, f, indent=2)
        os.replace(tmp, CFG_PATH)
    except OSError:
        pass

def update_pcfg(**kw):
    d = load_pcfg(); d.update(kw); save_pcfg(d); return d

# ----------------------------------------------------------------------------- server.properties
PROP_RULES = {"server-port": (1, 65535), "server-portv6": (1, 65535), "tick-distance": (4, 12), "view-distance": (5, 64), "player-idle-timeout": (0, 1440),
              "max-threads": (0, 256), "compression-threshold": (0, 65535), "max-players": (1, 1000)}

def validate_prop(k, v):
    """Return an error string, or None if the value is acceptable."""
    if "\n" in v or "\r" in v:
        return "no line breaks allowed"
    if k in PROP_RULES:
        try:
            n = int(v)
        except ValueError:
            return "must be a whole number"
        lo, hi = PROP_RULES[k]
        if not lo <= n <= hi:
            return f"must be {lo}-{hi}"
    if k == "server-name" and (not v.strip() or ";" in v):
        return "can't be empty or contain ';'"
    return None

def get_prop(d, k, default=""):
    try:
        with open(os.path.join(d, "server.properties"), encoding="utf-8") as f:
            for line in f:
                if line.startswith(k + "="):
                    return line.split("=", 1)[1].strip()
    except OSError:
        pass
    return default

def set_prop(d, k, v):
    """Set key=value, appending the key if it is missing. Returns False if the file doesn't exist yet."""
    p = os.path.join(d, "server.properties")
    try:
        with open(p, encoding="utf-8") as f:
            lines = f.read().splitlines()
    except OSError:
        return False
    for i, line in enumerate(lines):
        if line.startswith(k + "="):
            lines[i] = f"{k}={v}"; break
    else:
        lines.append(f"{k}={v}")
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    os.replace(tmp, p)
    return True

# ----------------------------------------------------------------------------- instances & add-ons
def list_instances():
    out = ["default"]
    try:
        base = os.path.realpath(SERVERS_DIR)
        out += sorted(
            n for n in os.listdir(SERVERS_DIR)
            if os.path.isdir(os.path.join(SERVERS_DIR, n))
            and not os.path.islink(os.path.join(SERVERS_DIR, n))
            and os.path.commonpath((base, os.path.realpath(os.path.join(SERVERS_DIR, n)))) == base
        )
    except OSError:
        pass
    return out

def resolve_dir(name):
    if name in ("", "default", None):
        return HOME_DIR
    raw = str(name)
    if "/" in raw or "\\" in raw:
        return HOME_DIR
    safe = os.path.basename(raw)
    if safe in ("", ".", ".."):
        return HOME_DIR
    base = os.path.realpath(SERVERS_DIR)
    path = os.path.join(base, safe)
    if os.path.islink(path):
        return HOME_DIR
    candidate = os.path.realpath(path)
    try:
        if os.path.commonpath((base, candidate)) != base:
            return HOME_DIR
    except ValueError:
        return HOME_DIR
    return candidate


def safe_srv_path(root_dir, rel_path=''):
    base = os.path.realpath(root_dir)
    clean = str(rel_path or '').replace('\\', '/').lstrip('/')
    target = os.path.realpath(os.path.join(base, clean))
    if os.path.commonpath((base, target)) != base:
        raise ValueError('Invalid path outside server directory')
    return target

def list_srv_files(root_dir, rel_path=''):
    target = safe_srv_path(root_dir, rel_path)
    if not os.path.isdir(target):
        raise ValueError('Directory not found')
    base = os.path.realpath(root_dir)
    entries = []
    for name in sorted(os.listdir(target), key=lambda n: (not os.path.isdir(os.path.join(target, n)), n.lower())):
        full = os.path.join(target, name)
        if os.path.islink(full): continue
        is_dir = os.path.isdir(full)
        try:
            st = os.stat(full)
            sz = 0 if is_dir else st.st_size
        except OSError:
            sz = 0
        entries.append({'name': name, 'rel': os.path.relpath(full, base).replace('\\', '/'), 'is_dir': is_dir, 'size': sz})
    cur_rel = '' if target == base else os.path.relpath(target, base).replace('\\', '/')
    return {'cwd': cur_rel, 'entries': entries}

MODS = [("Furniture Pack", "bf_furniture"), ("VeinMiner", "bf_veinminer"), ("TreeCapitator", "bf_treecap"),
        ("Death Graves", "bf_deathgraves"), ("Land Claims", "bf_claims"), ("Health Bar", "bf_healthbar"),
        ("1-Player Sleep", "bf_1psleep"), ("Auto-Smelt", "bf_autosmelt"), ("In-Game Commands (/igc)", "in_game_commands")]

def find_mod(folder):
    for root in (ROOT_DIR, HOME_DIR, os.path.join(ROOT_DIR, "..")):
        for rel in ("addons/builtin_mods", "builtin_mods", "addons"):
            p = os.path.join(root, rel, folder)
            if os.path.isfile(os.path.join(p, "manifest.json")):
                return os.path.abspath(p)
    return None

def _ver(v):
    if isinstance(v, str):
        v = [int(x) for x in re.findall(r"\d+", v)[:3]] or [1, 0, 0]
    return list(v)

def read_manifest(d):
    with open(os.path.join(d, "manifest.json"), encoding="utf-8-sig") as f:
        m = json.load(f)
    h = m["header"]
    kinds = {x.get("type") for x in m.get("modules", [])}
    if kinds & {"skin_pack", "world_template"}:
        raise ValueError("skin packs and world templates can't be installed on a dedicated server")
    kind = "resource" if ("resources" in kinds and not (kinds & {"data", "script"})) else "behavior"
    return {"name": h.get("name", "pack"), "uuid": h["uuid"], "version": _ver(h.get("version", [1, 0, 0])), "kind": kind}

def _write_json(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, path)

def world_pack_file(server_dir, kind):
    level = get_prop(server_dir, "level-name", "Bedrock level")
    if not level or "/" in level or "\\" in level or ".." in level:
        raise ValueError("unsafe level-name in server.properties")
    wdir = os.path.join(server_dir, "worlds", level)
    return os.path.join(wdir, "world_behavior_packs.json" if kind == "behavior" else "world_resource_packs.json")

def pack_installed(server_dir, src):
    try:
        info = read_manifest(src)
        with open(world_pack_file(server_dir, info["kind"]), encoding="utf-8") as f:
            return any(x.get("pack_id") == info["uuid"] for x in json.load(f))
    except Exception:
        return False

def install_pack(server_dir, src):
    """Copy a pack folder into the server and register it with the active world. Returns a status line."""
    info = read_manifest(src)
    sub = "behavior_packs" if info["kind"] == "behavior" else "resource_packs"
    folder = re.sub(r"[^A-Za-z0-9_.-]+", "_", os.path.basename(os.path.normpath(src))) or "pack"
    shutil.copytree(src, os.path.join(server_dir, sub, folder), dirs_exist_ok=True)
    jf = world_pack_file(server_dir, info["kind"])
    os.makedirs(os.path.dirname(jf), exist_ok=True)
    try:
        with open(jf, encoding="utf-8") as f:
            arr = json.load(f)
        if not isinstance(arr, list):
            arr = []
    except (OSError, ValueError):
        arr = []
    arr = [x for x in arr if x.get("pack_id") != info["uuid"]]
    arr.append({"pack_id": info["uuid"], "version": info["version"]})
    _write_json(jf, arr)
    return f"{info['name']} installed ({info['kind']} pack) - restart the server to load it"

def safe_extract(zp, dest, limit=500 * 1024 * 1024):
    with zipfile.ZipFile(zp) as z:
        if sum(i.file_size for i in z.infolist()) > limit:
            raise ValueError("archive is too large")
        base = os.path.realpath(dest)
        for n in z.namelist():
            if not os.path.realpath(os.path.join(dest, n)).startswith(base + os.sep) and os.path.realpath(os.path.join(dest, n)) != base:
                raise ValueError(f"unsafe path in archive: {n}")
        z.extractall(dest)

def import_addon_file(server_dir, path):
    """Install every pack inside a .mcpack/.mcaddon/.zip. Returns a list of status lines."""
    tmp = tempfile.mkdtemp(prefix="bf_import_")
    try:
        safe_extract(path, tmp)
        for _ in range(2):  # .mcaddon files often contain .mcpack files
            nested = [os.path.join(r, f) for r, _, fs in os.walk(tmp) for f in fs if f.lower().endswith((".mcpack", ".zip", ".mcaddon"))]
            if not nested:
                break
            for n in nested:
                dest = n + "_x"
                os.makedirs(dest, exist_ok=True)
                safe_extract(n, dest); os.remove(n)
        roots = []
        for r, dirs, fs in os.walk(tmp):
            if "manifest.json" in fs:
                roots.append(r); dirs[:] = []
        if not roots:
            return ["No manifest.json found - is this really a Bedrock add-on?"]
        out = []
        for r in roots:
            try:
                out.append(install_pack(server_dir, r))
            except Exception as e:
                out.append(f"{os.path.basename(r)}: {e}")
        return out
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

# ----------------------------------------------------------------------------- RakNet / LAN helpers
RAK_MAGIC = bytes.fromhex("00ffff00fefefefefdfdfdfd12345678")

def local_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))  # UDP connect sends nothing; it only picks the outgoing interface
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()

def behind_chromeos_nat(ip):
    return ip.startswith("100.115.92.")  # ChromeOS Linux container network: broadcasts never leave it

def raknet_pong(port, host="127.0.0.1", timeout=1.5):
    """Ask the real server for its RakNet pong (carries the exact MOTD/version/protocol). Returns bytes or None."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.settimeout(timeout)
    try:
        ping = b"\x01" + struct.pack(">q", int(time.time() * 1000)) + RAK_MAGIC + struct.pack(">q", secrets.randbits(63))
        s.sendto(ping, (host, port))
        data, _ = s.recvfrom(4096)
        return data if data and data[0] == 0x1C else None
    except OSError:
        return None
    finally:
        s.close()

def pong_motd(data):
    try:
        n = struct.unpack(">H", data[33:35])[0]
        return data[35:35 + n].decode("utf-8", "replace")
    except Exception:
        return ""

def all_bcast_targets(xbox_ip=""):
    targets = {"255.255.255.255", "224.0.0.1"}
    try:
        out = subprocess.getoutput("ip -o -4 addr show")
        for m in re.finditer(r"inet\s+(\d+\.\d+\.\d+\.\d+)/\d+(?:\s+brd\s+(\d+\.\d+\.\d+\.\d+))?", out):
            ip, brd = m.group(1), m.group(2)
            if not ip.startswith("127."):
                targets.add(brd or (ip.rsplit(".", 1)[0] + ".255"))
    except Exception: pass
    for tip in (xbox_ip or "").replace(",", " ").split():
        if re.match(r"^\d+\.\d+\.\d+\.\d+$", tip):
            targets.add(tip)
            targets.add(tip.rsplit(".", 1)[0] + ".255")
    return sorted(targets)

def lan_announce(port, xbox_ip="", server_dir=None):
    """Multi-subnet broadcast + direct unicast RakNet LAN discovery to Xbox IP."""
    set_prop(server_dir or HOME_DIR, "enable-lan-visibility", "true")
    pong = raknet_pong(port)
    if not pong:
        return False, "waiting for server pong on localhost"
    targets = all_bcast_targets(xbox_ip)
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sent = 0
    try:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        for t in targets:
            try:
                s.sendto(pong, (t, 19132))
                sent += 1
            except OSError: pass
        ip = local_ip()
        if behind_chromeos_nat(ip) and not xbox_ip.strip():
            return True, f"relaying to {sent} targets (tip: enter Xbox IP on Access tab for direct LAN)"
        return True, f"active on {sent} LAN targets ({', '.join(targets[:3])})"
    finally:
        s.close()

# ----------------------------------------------------------------------------- server process
GAMERULES = ("pvp", "domobspawning", "commandblocksenabled", "keepinventory", "mobgriefing", "dofiretick", "naturalregeneration", "showcoordinates", "dodaylightcycle", "doweathercycle")
RE_JOIN = re.compile(r"Player connected: (.+?), xuid:")
RE_LEAVE = re.compile(r"Player disconnected: (.+?), xuid:")
RE_VER = re.compile(r"\bVersion: (\d+(?:\.\d+)+)")

def sanitize_cmd(c, limit=512):
    c = (c or "").splitlines()[0] if (c or "").strip() else ""
    return re.sub(r"[\x00-\x1f\x7f]", "", c).strip()[:limit]

def event_message(text):
    kind, _, arg = text.partition(":")
    return {"started": "\U0001F7E2 Server is online", "stopped": "\U0001F534 Server stopped",
            "joined": f"\u2795 {arg} joined", "left": f"\u2796 {arg} left"}.get(kind)

class ServerCore:
    """Everything that talks to bedrock_server. No Tk in here, so the GUI, the web panel and Docker all share it."""
    def __init__(self, base_dir, emit=None):
        self.dir, self.emit = base_dir, emit or (lambda kind, text="": None)
        self.proc, self.players, self.version = None, set(), ""
        self.stopping, self.ready, self.watchdog = False, False, True
        self.log_buf, self.log_seq = deque(maxlen=2000), 0
        self._io, self._loglock, self._crashes = threading.Lock(), threading.Lock(), []
        self._saved, self._save_files, self._await_files = threading.Event(), None, False

    @property
    def running(self):
        p = self.proc
        return p is not None and p.poll() is None

    def log(self, text):
        with self._loglock:
            self.log_buf.append((self.log_seq, text)); self.log_seq += 1
        self.emit("log", text)

    def logs_since(self, seq):
        with self._loglock:
            return [(i, t) for i, t in self.log_buf if i >= seq], self.log_seq

    # -- lifecycle
    def start(self):
        if self.running:
            return False
        exe = os.path.join(self.dir, "bedrock_server.exe" if os.name == "nt" else "bedrock_server")
        if not os.path.isfile(exe):
            self.log(f"[Error] bedrock_server not found in {self.dir} - run scripts/install.sh first")
            return False
        if not os.access(exe, os.X_OK):
            try: os.chmod(exe, 0o755)
            except OSError: pass
        lib = os.environ.get("LD_LIBRARY_PATH")
        env = dict(os.environ, LD_LIBRARY_PATH=self.dir + (":" + lib if lib else ""))
        try:
            proc = subprocess.Popen([exe], cwd=self.dir, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, text=True, bufsize=1, errors="replace")
        except OSError as e:
            self.log(f"[Error] could not start server: {e}")
            return False
        self.proc, self.stopping, self.ready = proc, False, False
        self.players.clear(); self._await_files = False
        threading.Thread(target=self._reader, args=(proc,), daemon=True).start()
        self.emit("state")
        return True

    def _reader(self, proc):
        try:
            for raw in proc.stdout:
                line = raw.rstrip("\r\n")
                self._parse(line)
                self.log(line)
        except (OSError, ValueError):
            pass
        rc = proc.wait()
        self._exited(proc, rc)

    def _parse(self, line):
        if self._await_files:
            self._await_files = False
            self._save_files = self._parse_file_list(line)
            self._saved.set()
            return
        if "Data saved" in line:
            self._await_files = True
            return
        m = RE_VER.search(line)
        if m and not self.version:
            self.version = m.group(1)
        if "Server started." in line:
            self.ready = True
            self.emit("state"); self.emit("event", "started")
            self._apply_gamerules()
            return
        m = RE_JOIN.search(line)
        if m:
            self.players.add(m.group(1)); self.emit("state"); self.emit("event", "joined:" + m.group(1)); return
        m = RE_LEAVE.search(line)
        if m:
            self.players.discard(m.group(1)); self.emit("state"); self.emit("event", "left:" + m.group(1))

    @staticmethod
    def _parse_file_list(line):
        out = {}
        for item in line.split(", "):
            name, sep, size = item.rpartition(":")
            if not sep or not size.strip().isdigit():
                return None
            out[name.strip()] = int(size)
        return out or None

    def _exited(self, proc, rc):
        if proc is not self.proc:
            return
        self.players.clear(); self.ready = False
        self.log(f"[Server] exited (code {rc})")
        self.emit("state"); self.emit("event", "stopped")
        if self.watchdog and not self.stopping and rc != 0:
            self._try_restart()

    def _try_restart(self):
        now = time.time()
        self._crashes = [t for t in self._crashes if now - t < 600] + [now]
        if len(self._crashes) > 3:
            self.log("[Watchdog] 3 crashes in 10 minutes - giving up. Check the log above."); return
        self.log("[Watchdog] server crashed - restarting in 5 seconds")
        def go():
            if not self.stopping and not self.running:
                self.start()
        threading.Timer(5, go).start()

    def send(self, cmd):
        cmd = sanitize_cmd(cmd)
        if not cmd:
            return False
        with self._io:
            p = self.proc
            if p is None or p.poll() is not None:
                return False
            try:
                p.stdin.write(cmd + "\n"); p.stdin.flush(); return True
            except (OSError, ValueError):
                return False

    def stop(self):
        self.stopping = True
        return self.send("stop")

    def shutdown(self, timeout=20):
        p = self.proc
        if not p or p.poll() is not None:
            return
        self.stop()
        try:
            p.wait(timeout)
        except subprocess.TimeoutExpired:
            p.terminate()
            try: p.wait(5)
            except subprocess.TimeoutExpired: p.kill()

    def _apply_gamerules(self):
        for k, v in load_pcfg().get("gamerules", {}).items():
            if k in GAMERULES:
                self.send(f"gamerule {k} {'true' if v else 'false'}")

    def update_engine(self):
        if self.running:
            return False, "Stop the server before updating the Bedrock engine"
        backup_path, backup_message = self.backup("pre_update")
        if os.path.isdir(os.path.join(self.dir, "worlds")) and not backup_path:
            return False, f"Engine update cancelled: {backup_message}"
        plat = "serverBedrockWindows" if os.name == "nt" else "serverBedrockLinux"
        tmp = None
        try:
            req = urllib.request.Request(
                "https://minecraft-services.net",
                headers={"User-Agent": UA},
            )
            links = json.loads(urllib.request.urlopen(req, timeout=20).read()).get("result", {}).get("links", [])
            url = next(x["downloadUrl"] for x in links if x.get("downloadType") == plat)
            tmp = tempfile.mkdtemp(prefix="bf_upd_")
            zp = os.path.join(tmp, "bds.zip")
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=120) as r, open(zp, "wb") as f:
                shutil.copyfileobj(r, f)
            ex = os.path.join(tmp, "ex"); os.makedirs(ex, exist_ok=True)
            safe_extract(zp, ex)
            keep = {"server.properties", "allowlist.json", "permissions.json", "panel_config.json", "gui.py", "icon.png", "launch.sh"}
            for name in os.listdir(ex):
                if name in keep or name.startswith("worlds") or name == "backups": continue
                src, dst = os.path.join(ex, name), os.path.join(self.dir, name)
                if os.path.isdir(src): shutil.copytree(src, dst, dirs_exist_ok=True)
                else: shutil.copy2(src, dst)
            engine = os.path.join(self.dir, "bedrock_server.exe" if os.name == "nt" else "bedrock_server")
            if os.name != "nt" and os.path.isfile(engine):
                os.chmod(engine, 0o755)
            return True, f"Updated engine from {os.path.basename(url)}"
        except Exception as e:
            return False, f"Engine update failed: {e}"
        finally:
            if tmp:
                shutil.rmtree(tmp, ignore_errors=True)

    # -- backups
    @property
    def backup_dir(self):
        return os.path.join(self.dir, "backups")

    def backup(self, prefix="world"):
        """Snapshot worlds/ into backups/. While the server runs this uses save hold/query/resume. Returns (path, message)."""
        wd = os.path.join(self.dir, "worlds")
        if not os.path.isdir(wd):
            return None, "No worlds folder yet - start the server once first"
        os.makedirs(self.backup_dir, exist_ok=True)
        out = os.path.join(self.backup_dir, f"{prefix}_{time.strftime('%Y%m%d_%H%M%S')}.zip")
        tmp, held, files = out + ".part", False, None
        try:
            if self.running and self.ready:
                self._saved.clear(); self._save_files = None; self._await_files = False
                self.send("save hold"); held = True
                deadline = time.time() + 20
                while not self._saved.is_set() and time.time() < deadline:
                    time.sleep(1); self.send("save query")
                if not self._saved.is_set():
                    return None, "Timed out waiting for the server to finish saving"
                files = self._save_files
            with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
                for root, _, fs in os.walk(wd):
                    for f in fs:
                        fp = os.path.join(root, f)
                        arc = os.path.relpath(fp, wd).replace(os.sep, "/")
                        if files and arc in files:
                            with open(fp, "rb") as fh:
                                z.writestr(arc, fh.read(files[arc]))
                        else:
                            z.write(fp, arc)
            os.replace(tmp, out)
        except OSError as e:
            try: os.remove(tmp)
            except OSError: pass
            return None, f"Backup failed: {e}"
        finally:
            if held:
                self.send("save resume")
        return out, os.path.basename(out)

    def prune(self, prefix, keep):
        old = [b for b in self.list_backups() if os.path.basename(b).startswith(prefix + "_")][keep:]
        for b in old:
            try: os.remove(b)
            except OSError: pass

    def list_backups(self):
        try:
            fs = [os.path.join(self.backup_dir, f) for f in os.listdir(self.backup_dir) if f.endswith(".zip")]
        except OSError:
            return []
        return sorted(fs, key=lambda p: os.path.getmtime(p), reverse=True)

    def delete_backup(self, fp):
        real = os.path.realpath(fp)
        if os.path.dirname(real) != os.path.realpath(self.backup_dir):
            return False
        try: os.remove(real); return True
        except OSError: return False

    def restore_backup(self, fp):
        """Replace worlds/ from a zip. The old worlds folder is kept as worlds_pre_restore_<time>. Returns (ok, message)."""
        if self.running:
            return False, "Stop the server before restoring a backup"
        tmp = None
        try:
            with zipfile.ZipFile(fp) as z:
                names = z.namelist()
            if any(n.startswith("/") or ".." in n.split("/") for n in names):
                return False, "Backup contains unsafe paths - refusing to restore"
            strip = "worlds/" if names and all(n.startswith("worlds/") for n in names) else ""
            if not any(n[len(strip):].split("/")[-1] == "level.dat" for n in names):
                return False, "No world (level.dat) found inside this backup"
            tmp = tempfile.mkdtemp(prefix="restore_", dir=self.dir)
            safe_extract(fp, tmp)
            src = os.path.join(tmp, "worlds") if strip else tmp
            wd, old = os.path.join(self.dir, "worlds"), None
            if os.path.isdir(wd):
                old = f"{wd}_pre_restore_{time.strftime('%Y%m%d_%H%M%S')}_{secrets.token_hex(2)}"
                os.replace(wd, old)
            try:
                shutil.move(src, wd)
            except OSError:
                if old: os.replace(old, wd)
                raise
            return True, "Restored " + os.path.basename(fp) + (f" (previous worlds kept as {os.path.basename(old)})" if old else "")
        except (OSError, ValueError, zipfile.BadZipFile) as e:
            return False, f"Restore failed: {e}"
        finally:
            if tmp: shutil.rmtree(tmp, ignore_errors=True)

# ----------------------------------------------------------------------------- Xbox Friends broadcast (MCXboxBroadcast)
class XboxBroadcast:
    def __init__(self, log):
        self.log, self.proc = log, None

    @property
    def jar(self):
        return os.path.join(XBOX_DIR, "MCXboxBroadcastStandalone.jar")

    @property
    def running(self):
        return self.proc is not None and self.proc.poll() is None

    def start(self):
        if self.running:
            return True
        if not shutil.which("java"):
            self.log("[Xbox] Java not found - install openjdk-21-jre-headless"); return False
        if not os.path.isfile(self.jar):
            self.log(f"[Xbox] {self.jar} is missing - use 'Get Xbox Broadcast' on the Access page"); return False
        try:
            self.proc = subprocess.Popen(["java", "-jar", self.jar], cwd=XBOX_DIR, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                         stderr=subprocess.STDOUT, text=True, bufsize=1, errors="replace")
        except OSError as e:
            self.log(f"[Xbox] could not start: {e}"); return False
        threading.Thread(target=self._read, args=(self.proc,), daemon=True).start()
        self.log("[Xbox] started - watch this console for the Microsoft sign-in link/code (use your ALT account)")
        return True

    def _read(self, p):
        for line in p.stdout:
            self.log("[Xbox] " + line.rstrip())
        self.log("[Xbox] stopped")

    def stop(self):
        if self.running:
            self.proc.terminate()

    def download(self):
        """Fetch the latest MCXboxBroadcastStandalone.jar from GitHub. Returns (ok, message)."""
        try:
            req = urllib.request.Request("https://api.github.com/repos/rtm516/MCXboxBroadcast/releases/latest", headers={"User-Agent": UA})
            data = json.loads(urllib.request.urlopen(req, timeout=20).read())
            url = next(a["browser_download_url"] for a in data["assets"] if a["name"] == "MCXboxBroadcastStandalone.jar")
            os.makedirs(XBOX_DIR, exist_ok=True)
            tmp = self.jar + ".part"
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=60) as r, open(tmp, "wb") as f:
                shutil.copyfileobj(r, f)
            os.replace(tmp, self.jar)
            return True, "Downloaded MCXboxBroadcastStandalone.jar"
        except (OSError, ValueError, StopIteration, KeyError) as e:
            return False, f"Download failed: {e}"

# ----------------------------------------------------------------------------- Discord bridge
class DiscordBridge:
    """Webhook alerts plus (optional) two-way chat and admin-only !cmd through a bot token."""
    API = "https://discord.com/api/v10/channels/"

    def __init__(self, cfg, get_core, log):
        self.cfg, self.get_core, self.log = cfg, get_core, log   # cfg() -> dict, read-only from here
        self.last_id, self.backoff_until, self._stop = None, 0, threading.Event()

    def notify(self, msg, force=False):
        c = self.cfg(); url = (c.get("hook") or "").strip()
        if not msg or not (force or c.get("on")) or not url.startswith("https://"):
            return
        def go():
            try:
                req = urllib.request.Request(url, data=json.dumps({"content": msg[:1900]}).encode(),
                                             headers={"Content-Type": "application/json", "User-Agent": UA})
                urllib.request.urlopen(req, timeout=8).close()
            except (OSError, ValueError) as e:
                self.log(f"[Discord] webhook failed: {e}")
        threading.Thread(target=go, daemon=True).start()

    def start(self):
        threading.Thread(target=self._loop, daemon=True).start()

    def close(self):
        self._stop.set()

    def _loop(self):
        while not self._stop.wait(4):
            c = self.cfg()
            if c.get("on") and (c.get("tok") or "").strip() and (c.get("chan") or "").strip() and time.time() >= self.backoff_until:
                try: self.poll(c)
                except Exception as e: self.log(f"[Discord] poll error: {e}")

    def poll(self, c):
        chan = re.sub(r"\D", "", c["chan"])
        if not chan:
            return
        q = "limit=1" if self.last_id is None else f"limit=20&after={self.last_id}"
        req = urllib.request.Request(f"{self.API}{chan}/messages?{q}", headers={"Authorization": f"Bot {c['tok'].strip()}", "User-Agent": UA})
        try:
            msgs = json.loads(urllib.request.urlopen(req, timeout=6).read())
        except urllib.error.HTTPError as e:
            if e.code == 429:
                self.backoff_until = time.time() + 30
            elif e.code in (401, 403):
                self.backoff_until = time.time() + 120; self.log("[Discord] bot token rejected or missing channel access")
            return
        except (OSError, ValueError):
            return
        first = self.last_id is None
        msgs.sort(key=lambda m: int(m["id"]))
        if msgs:
            self.last_id = msgs[-1]["id"]
        elif first:
            self.last_id = "0"
        if first:
            return  # baseline only: never replay old messages
        admins = {x.strip() for x in (c.get("admins") or "").split(",") if x.strip()}
        core = self.get_core()
        for m in msgs:
            if m.get("author", {}).get("bot"):
                continue
            text, uid = (m.get("content") or "").strip(), str(m["author"]["id"])
            if text.startswith("!cmd "):
                cmd = sanitize_cmd(text[5:])
                if uid in admins and cmd:
                    ok = core.send(cmd)
                    self.notify(f"\u26A1 `{cmd}`" if ok else "Server is not running", force=True)
            elif text:
                who = re.sub(r"[\x00-\x1f\u00a7]", "", m["author"].get("username", "?"))[:32]
                body = re.sub(r"[\x00-\x1f\u00a7]", " ", text)[:120]
                core.send("tellraw @a " + json.dumps({"rawtext": [{"text": f"\u00a79[Discord] \u00a7b{who}: \u00a7f{body}"}]}))

# ----------------------------------------------------------------------------- web panel
WEAK_PINS = {"", "1234", "123456", "000000", "111111", "0000", "password", "admin"}

LOGIN_HTML = """<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>BedrockForge</title>
<style>body{background:#0a0c10;color:#e2e8f0;font:16px system-ui;display:grid;place-items:center;height:100vh;margin:0}
form{background:#0d0f14;border:1px solid #1e2433;border-radius:16px;padding:28px;width:280px}h1{font-size:18px;color:#00f5d4;margin:0 0 16px}
input,button{width:100%;box-sizing:border-box;padding:10px;border-radius:10px;border:1px solid #1e2433;background:#050507;color:#e2e8f0;margin-top:8px}
button{background:#00f5d4;color:#050507;font-weight:700;cursor:pointer}.e{color:#f43f5e;font-size:14px;margin-top:8px}</style>
<form method=post action=/login><h1>BedrockForge</h1><input name=pin type=password placeholder=PIN autofocus autocomplete=current-password><button>Unlock</button>__ERR__</form>"""

PANEL_HTML = """<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>BedrockForge v__VER__</title>
<style>
*{box-sizing:border-box}body{background:#050507;color:#e2e8f0;font:14px system-ui,sans-serif;margin:0;padding:16px;max-width:980px;margin-inline:auto}
.top{background:#0d0f14;border:1px solid #1e2433;border-radius:16px;padding:14px 18px;display:flex;flex-wrap:wrap;gap:10px;align-items:center;justify-content:space-between;margin-bottom:14px}
.brand{font-weight:800;color:#00f5d4;letter-spacing:.5px;font-size:16px}#st{font:700 12px ui-monospace,monospace;background:#050507;padding:6px 12px;border-radius:99px;border:1px solid #1e2433}
.card{background:#0d0f14;border:1px solid #1e2433;border-radius:16px;padding:16px;margin-bottom:14px}
h2{font-size:12px;text-transform:uppercase;letter-spacing:1px;color:#00f5d4;margin:0 0 10px}
button,input{padding:8px 14px;border-radius:99px;border:1px solid #1e2433;background:#161922;color:#e2e8f0;font-weight:600}
button{cursor:pointer;transition:.15s}button:hover{filter:brightness(1.15)}.g{background:#16a34a;border:0}.r{background:#e11d48;border:0}.b{background:#0284c7;border:0}
.row{display:flex;flex-wrap:wrap;gap:8px;align-items:center}
#log{background:#050507;border:1px solid #1e2433;border-radius:12px;padding:12px;height:44vh;overflow:auto;white-space:pre-wrap;font:12px ui-monospace,monospace;margin:10px 0}
.cmdbar{display:flex;gap:8px}#cmd{flex:1;background:#050507;color:#00f5d4;font-family:ui-monospace,monospace}
.bak{display:flex;justify-content:space-between;align-items:center;background:#050507;border:1px solid #1e2433;border-radius:12px;padding:8px 12px;margin-top:6px;font:12px ui-monospace,monospace}
.chip{background:#161922;border:1px solid #1e2433;border-radius:99px;padding:5px 12px;display:inline-flex;gap:8px;align-items:center;margin:3px}
</style>
<div class=top><div class=row><span class=brand>BEDROCKFORGE v__VER__ <small style="background:#f59e0b;color:#050507;padding:2px 7px;border-radius:99px;font-size:10px;vertical-align:middle">BETA</small></span><span id=st>...</span></div>
<div class=row><button class=g onclick="act('start')">▶ Start</button><button class=r onclick="act('stop')">⏹ Stop</button><button class=b onclick="act('backup')">💾 Backup</button><button onclick="act('logout')">Log out</button></div></div>
<div class=card><h2>Live Console & Quick Actions</h2>
<div class=row><button onclick="sc('time set day')">☀️ Day</button><button onclick="sc('weather clear')">🌤️ Clear</button><button onclick="sc('list')">📋 List</button><button onclick="sc('gamerule keepinventory true')">🎒 KeepInv ON</button><button onclick="sc('gamerule mobgriefing false')">🛡️ NoGrief</button></div>
<div id=log></div><div class=cmdbar><input id=cmd placeholder="Enter server command (e.g. say Hello)..." autocomplete=off><button class=b onclick=send()>Send ➤</button></div></div>
<div class=card><h2>Online Players & Allowlist</h2><div id=pl style="margin-bottom:10px;color:#94a3b8">No players online</div>
<div class=row><input id=gt placeholder="Gamertag to whitelist..."><button class=g onclick=wl('add')>+ Whitelist</button><button class=r onclick=wl('remove')>- Remove</button></div></div>
<div class=card><h2>World Backups (One-Click Download)</h2><div id=baks style="color:#94a3b8">Loading...</div></div>
<div class=card><h2>File Manager (Pterodactyl Style)</h2>
<div class=row style="margin-bottom:8px">
<button onclick="fNav('')">Root</button>
<button onclick="fUp()">Up</button>
<span id=fcwd style="font:12px ui-monospace,monospace;color:#00f5d4;padding:4px 8px">/</span>
<button class=g onclick="fNewFile()">+ File</button>
<button class=b onclick="fNewDir()">+ Folder</button>
</div>
<div id=flist style="color:#94a3b8">Loading files...</div>
<div id=fed style="display:none;margin-top:12px;border-top:1px solid #1e2433;padding-top:12px">
<div class=row style="justify-content:space-between;margin-bottom:6px"><b id=fed_name style="color:#00f5d4;font-family:ui-monospace,monospace"></b>
<div class=row><button class=g onclick="fSave()">Save</button><button onclick="document.getElementById('fed').style.display='none'">Close</button></div></div>
<textarea id=fed_txt style="width:100%;height:240px;background:#050507;color:#e2e8f0;border:1px solid #1e2433;border-radius:12px;padding:10px;font:12px ui-monospace,monospace"></textarea>
</div></div>

<script>
const H={'X-BF':'1','Content-Type':'application/json'};let since=0;
async function api(p,b){const r=await fetch(p,b?{method:'POST',headers:H,body:JSON.stringify(b)}:{headers:H});if(r.status==401){location.reload();return null}return r.json()}
async function act(a){await api('/api/'+a,{});if(a=='logout')location.reload();if(a=='backup')setTimeout(loadBaks,2500)}
async function sc(c){await api('/api/cmd',{cmd:c})}
async function send(){const i=document.getElementById('cmd');if(i.value){await sc(i.value);i.value=''}}
async function wl(op){const i=document.getElementById('gt');if(i.value){await sc('allowlist '+op+' "'+i.value.replace(/"/g,'')+'"');i.value=''}}
document.getElementById('cmd').addEventListener('keydown',e=>{if(e.key=='Enter')send()});
async function loadBaks(){const d=await api('/api/backups');if(!d)return;const el=document.getElementById('baks');
el.innerHTML=d.files.length?d.files.map(f=>`<div class=bak><span>${f.name} (${f.size})</span><a href="/api/backups/download?file=${encodeURIComponent(f.name)}" style="color:#00f5d4;text-decoration:none;font-weight:700">⬇ Download</a></div>`).join(''):'No backups yet.'}
async function tick(){const s=await api('/api/status');if(s){
const st=document.getElementById('st');st.textContent=(s.ready?'● ONLINE':s.running?'● STARTING':'● OFFLINE')+' | '+s.players.length+' online';
st.style.color=s.ready?'#00ff87':s.running?'#f59e0b':'#f43f5e';
document.getElementById('pl').innerHTML=s.players.length?s.players.map(p=>`<span class=chip><b>${p}</b><button onclick="sc('op \"${p}\"')">Op</button><button class=r onclick="sc('kick \"${p}\"')">Kick</button></span>`).join(''):'No players online'}
const l=await api('/api/log?since='+since);if(l){const el=document.getElementById('log');const stick=el.scrollTop+el.clientHeight>=el.scrollHeight-30;
for(const x of l.lines)el.appendChild(document.createTextNode(x[1]+'\n'));since=l.next;if(stick)el.scrollTop=el.scrollHeight}}
let fCwd='',fEditPath='';
function fmtSz(b){return b>=1048576?(b/1048576).toFixed(1)+' MB':Math.max(1,Math.round(b/1024))+' KB'}
async function fNav(p){fCwd=p||'';const d=await api('/api/files/list?path='+encodeURIComponent(fCwd));if(!d||d.error)return;
document.getElementById('fcwd').textContent='/'+d.cwd;const el=document.getElementById('flist');
el.innerHTML=d.entries.length?d.entries.map(e=>{const q=e.rel.replace(/'/g,"\\'");const act=e.is_dir?'<button class=b onclick="fNav(\''+q+'\')">Open</button>':'<button class=b onclick="fOpen(\''+q+'\')">Edit</button><a href="/api/files/download?path='+encodeURIComponent(e.rel)+'" style="color:#00f5d4;text-decoration:none;font-weight:700;padding:0 6px">DL</a>';return '<div class=bak><span>'+(e.is_dir?'[DIR]':'[FILE]')+' <b>'+e.name+'</b> '+(e.is_dir?'':'('+fmtSz(e.size)+')')+'</span><span class=row>'+act+'<button class=r onclick="fDel(\''+q+'\')">Del</button></span></div>'}).join(''):'Empty folder.'}
function fUp(){if(!fCwd)return;const parts=fCwd.split('/');parts.pop();fNav(parts.join('/'))}
async function fOpen(p){const d=await api('/api/files/read?path='+encodeURIComponent(p));if(!d||d.error){alert(d?d.error:'Cannot open file');return}
fEditPath=p;document.getElementById('fed_name').textContent=p;document.getElementById('fed_txt').value=d.content;document.getElementById('fed').style.display='block'}
async function fSave(){if(!fEditPath)return;const d=await api('/api/files/write',{path:fEditPath,content:document.getElementById('fed_txt').value});if(d&&d.ok){alert('Saved!');fNav(fCwd)}else alert(d?d.error:'Save failed')}
async function fNewFile(){const n=prompt('New file name (e.g. notes.txt):');if(!n)return;const rel=(fCwd?fCwd+'/':'')+n;const d=await api('/api/files/write',{path:rel,content:''});if(d&&d.ok){fNav(fCwd);fOpen(rel)}else alert(d?d.error:'Failed')}
async function fNewDir(){const n=prompt('New folder name:');if(!n)return;const rel=(fCwd?fCwd+'/':'')+n;const d=await api('/api/files/mkdir',{path:rel});if(d&&d.ok)fNav(fCwd);else alert(d?d.error:'Failed')}
async function fDel(p){if(!confirm('Delete '+p+'?'))return;const d=await api('/api/files/delete',{path:p});if(d&&d.ok){if(fEditPath===p)document.getElementById('fed').style.display='none';fNav(fCwd)}else alert(d?d.error:'Delete failed')}
tick();loadBaks();fNav('');setInterval(tick,1500);setInterval(loadBaks,10000);
</script>"""

class WebPanel:
    def __init__(self, get_core, host, port, pin, log, get_xbox=None):
        if host not in ("127.0.0.1", "localhost", "::1") and (len(pin) < 6 or pin.lower() in WEAK_PINS or pin.lower().startswith("change")):
            raise ValueError("refusing to expose the web panel beyond localhost with a weak PIN - set BEDROCKFORGE_PIN to something of 6+ characters")
        self.get_core, self.host, self.port, self.pin, self.log = get_core, host, int(port), pin, log
        self.sessions, self.fails, self.httpd = {}, {}, None
        self.lock = threading.Lock()

    def url(self):
        return f"http://{'127.0.0.1' if self.host in ('0.0.0.0', '') else self.host}:{self.port}"

    def start(self):
        panel = self
        class H(BaseHTTPRequestHandler):
            server_version = "BedrockForge"
            def log_message(self, *a): pass
            def _send(self, code, body, ctype="text/html; charset=utf-8", extra=None):
                b = body.encode() if isinstance(body, str) else body
                self.send_response(code)
                for k, v in {"Content-Type": ctype, "Content-Length": str(len(b)), "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
                             "X-Frame-Options": "DENY", "Content-Security-Policy": "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; form-action 'self'"}.items():
                    self.send_header(k, v)
                for k, v in (extra or []):
                    self.send_header(k, v)
                self.end_headers(); self.wfile.write(b)
            def _json(self, obj, code=200): self._send(code, json.dumps(obj), "application/json")
            def _token(self):
                for part in (self.headers.get("Cookie") or "").split(";"):
                    k, _, v = part.strip().partition("=")
                    if k == "bf_session": return v
                return ""
            def _authed(self):
                with panel.lock:
                    exp = panel.sessions.get(self._token())
                    if exp and exp > time.time(): return True
                    panel.sessions.pop(self._token(), None)
                return False
            def _body(self, limit=4096):
                n = int(self.headers.get("Content-Length") or 0)
                return self.rfile.read(n) if 0 <= n <= limit else b""
            def do_GET(self):
                path, _, qs = self.path.partition("?")
                if path == "/":
                    return self._send(200, PANEL_HTML.replace("__VER__", VERSION) if self._authed() else LOGIN_HTML.replace("__ERR__", ""))
                if path == "/api/files/list" and self._authed():
                    m = re.search(r"path=([^&]*)", qs)
                    rel = unquote_plus(m.group(1)) if m else ""
                    try: return self._json(list_srv_files(panel.get_core().dir, rel))
                    except ValueError as e: return self._json({"error": str(e)}, 400)
                if path == "/api/files/read" and self._authed():
                    m = re.search(r"path=([^&]+)", qs)
                    rel = unquote_plus(m.group(1)) if m else ""
                    try:
                        fp = safe_srv_path(panel.get_core().dir, rel)
                        if not os.path.isfile(fp) or os.path.getsize(fp) > 512 * 1024:
                            return self._json({"error": "File too large or not a regular file"}, 400)
                        with open(fp, "r", encoding="utf-8", errors="replace") as f:
                            return self._json({"path": rel, "content": f.read()})
                    except ValueError as e:
                        return self._json({"error": str(e)}, 400)
                if path == "/api/files/download" and self._authed():
                    m = re.search(r"path=([^&]+)", qs)
                    rel = unquote_plus(m.group(1)) if m else ""
                    try:
                        fp = safe_srv_path(panel.get_core().dir, rel)
                        if os.path.isfile(fp):
                            with open(fp, "rb") as f: data = f.read()
                            return self._send(200, data, "application/octet-stream", [("Content-Disposition", f'attachment; filename="{os.path.basename(fp)}"')])
                    except ValueError:
                        pass
                    return self._json({"error": "not found"}, 404)
                if path == "/api/backups/download" and self._authed():
                    m = re.search(r"file=([^&]+)", qs)
                    fn = os.path.basename(unquote_plus(m.group(1))) if m else ""
                    fp = os.path.realpath(os.path.join(panel.get_core().backup_dir, fn))
                    if fn.endswith(".zip") and os.path.dirname(fp) == os.path.realpath(panel.get_core().backup_dir) and os.path.isfile(fp):
                        with open(fp, "rb") as fh: data = fh.read()
                        return self._send(200, data, "application/zip", [("Content-Disposition", f'attachment; filename="{fn}"')])
                    return self._send(404, "Not found", "text/plain")
                if not self._authed() or self.headers.get("X-BF") != "1":
                    return self._json({"error": "unauthorized"}, 401)
                core = panel.get_core()
                if path == "/api/status":
                    return self._json({"running": core.running, "ready": core.ready, "players": sorted(core.players), "version": core.version})
                if path == "/api/log":
                    m = re.search(r"since=(\d+)", qs)
                    lines, nxt = core.logs_since(int(m.group(1)) if m else 0)
                    return self._json({"lines": lines[-500:], "next": nxt})
                if path == "/api/backups":
                    out = []
                    for fp in core.list_backups()[:15]:
                        b = os.path.getsize(fp)
                        out.append({"name": os.path.basename(fp), "size": f"{b/1048576:.1f} MB" if b >= 1048576 else f"{max(1, b//1024)} KB"})
                    return self._json({"files": out})
                self._json({"error": "not found"}, 404)
            def do_POST(self):
                ip = self.client_address[0]
                if self.path == "/login":
                    now = time.time()
                    cnt, until = panel.fails.get(ip, (0, 0))
                    if until > now:
                        return self._send(429, LOGIN_HTML.replace("__ERR__", "<div class=e>Too many attempts - wait a minute.</div>"))
                    pin = re.sub(r"^pin=", "", self._body(1024).decode("utf-8", "ignore").split("&")[0])
                    if hmac.compare_digest(unquote_plus(pin).encode(), panel.pin.encode()):
                        tok = secrets.token_urlsafe(32)
                        with panel.lock:
                            panel.sessions = {k: v for k, v in panel.sessions.items() if v > now}
                            panel.sessions[tok] = now + 12 * 3600
                        panel.fails.pop(ip, None)
                        return self._send(303, "", extra=[("Location", "/"), ("Set-Cookie", f"bf_session={tok}; HttpOnly; SameSite=Strict; Path=/; Max-Age=43200")])
                    cnt += 1
                    panel.fails[ip] = (cnt, now + 60 if cnt >= 5 else 0)
                    return self._send(401, LOGIN_HTML.replace("__ERR__", "<div class=e>Wrong PIN.</div>"))
                if not self._authed() or self.headers.get("X-BF") != "1":
                    return self._json({"error": "unauthorized"}, 401)
                try: body = json.loads(self._body() or b"{}")
                except ValueError: body = {}
                core = panel.get_core()
                if self.path == "/api/cmd": return self._json({"ok": core.send(str(body.get("cmd", "")))})
                if self.path == "/api/start": return self._json({"ok": core.start()})
                if self.path == "/api/stop": return self._json({"ok": core.stop()})
                if self.path == "/api/backup":
                    threading.Thread(target=lambda: core.log("[Backup] " + core.backup()[1]), daemon=True).start()
                    return self._json({"ok": True})
                if self.path == "/api/files/write":
                    try:
                        d = json.loads(self._body(512 * 1024) or b"{}")
                        fp = safe_srv_path(panel.get_core().dir, d.get("path", ""))
                        os.makedirs(os.path.dirname(fp), exist_ok=True)
                        with open(fp, "w", encoding="utf-8") as f:
                            f.write(str(d.get("content", "")))
                        return self._json({"ok": True})
                    except Exception as e:
                        return self._json({"error": str(e)}, 400)
                if self.path == "/api/files/mkdir":
                    try:
                        d = json.loads(self._body() or b"{}")
                        fp = safe_srv_path(panel.get_core().dir, d.get("path", ""))
                        os.makedirs(fp, exist_ok=True)
                        return self._json({"ok": True})
                    except Exception as e:
                        return self._json({"error": str(e)}, 400)
                if self.path == "/api/files/delete":
                    try:
                        d = json.loads(self._body() or b"{}")
                        fp = safe_srv_path(panel.get_core().dir, d.get("path", ""))
                        if fp == os.path.realpath(panel.get_core().dir):
                            return self._json({"error": "Cannot delete server root"}, 400)
                        if os.path.isdir(fp): shutil.rmtree(fp)
                        elif os.path.isfile(fp): os.remove(fp)
                        return self._json({"ok": True})
                    except Exception as e:
                        return self._json({"error": str(e)}, 400)
                if self.path == "/api/logout":
                    with panel.lock: panel.sessions.pop(self._token(), None)
                    return self._json({"ok": True})
                self._json({"error": "not found"}, 404)
        self.httpd = ThreadingHTTPServer((self.host, self.port), H)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def stop(self):
        if self.httpd:
            self.httpd.shutdown(); self.httpd.server_close(); self.httpd = None

def ensure_web_pin():
    pin = os.environ.get("BEDROCKFORGE_PIN") or load_pcfg().get("web_pin")
    if not pin:
        pin = f"{secrets.randbelow(10**6):06d}"
        update_pcfg(web_pin=pin)
    return str(pin)

# ----------------------------------------------------------------------------- headless runner (Docker / servers without a display)
def run_headless():
    name = os.environ.get("BEDROCKFORGE_SERVER", "default")
    core = ServerCore(resolve_dir(name))
    cfg = {"hook": os.environ.get("BEDROCKFORGE_DISCORD_WEBHOOK", ""), "tok": os.environ.get("BEDROCKFORGE_DISCORD_TOKEN", ""),
           "chan": os.environ.get("BEDROCKFORGE_DISCORD_CHANNEL", ""), "admins": os.environ.get("BEDROCKFORGE_DISCORD_ADMINS", ""),
           "on": bool(os.environ.get("BEDROCKFORGE_DISCORD_WEBHOOK") or os.environ.get("BEDROCKFORGE_DISCORD_TOKEN"))}
    discord = DiscordBridge(lambda: cfg, lambda: core, print)
    def emit(kind, text=""):
        if kind == "log": print(text, flush=True)
        elif kind == "event": discord.notify(event_message(text))
    core.emit = emit
    core.watchdog = load_pcfg().get("watchdog", True)
    discord.start()
    web = None
    try:
        web = WebPanel(lambda: core, os.environ.get("BEDROCKFORGE_HOST", "127.0.0.1"), os.environ.get("BEDROCKFORGE_PORT", "8080"), ensure_web_pin(), print)
        web.start(); print(f"[Web] panel listening on {web.host}:{web.port}", flush=True)
    except (ValueError, OSError) as e:
        print(f"[Web] panel disabled: {e}", flush=True)
    stop = threading.Event()
    for s in (signal.SIGINT, signal.SIGTERM):
        signal.signal(s, lambda *_: stop.set())
    core.start()
    stop.wait()
    print("[BedrockForge] shutting down...", flush=True)
    core.shutdown(); discord.close()
    if web: web.stop()

# ----------------------------------------------------------------------------- themes & translations
THEMES = {
    "Cyber Teal": ("#050507", "#0a0c10", "#0d0f14", "#00f5d4", "#1e2433"),
    "Emerald Creeper": ("#040806", "#08120c", "#0c1a12", "#10b981", "#1b3326"),
    "Amethyst Purple": ("#07050a", "#0e0a14", "#140f1d", "#a855f7", "#291d3a"),
    "Crimson Nether": ("#090405", "#14080a", "#1c0c10", "#f43f5e", "#381820"),
    "Gold Bastion": ("#080704", "#120f08", "#1a160c", "#f59e0b", "#362d18"),
}
LANGS = {
    "EN": ("Console","Sliders","Discord","Access","Backups","Add-Ons","World","Config","Files"),
    "ES": ("Consola","Controles","Discord","Acceso","Copias","Mods","Mundo","Ajustes","Archivos"),
    "FR": ("Console","Réglages","Discord","Accès","Sauvegardes","Mods","Monde","Config","Fichiers"),
    "DE": ("Konsole","Regler","Discord","Zugang","Backups","Mods","Welt","Config","Dateien"),
    "PT": ("Console","Controles","Discord","Acesso","Backups","Mods","Mundo","Config","Arquivos"),
    "IT": ("Console","Controlli","Discord","Accesso","Backup","Mod","Mondo","Config","File"),
    "NL": ("Console","Regelaars","Discord","Toegang","Back-ups","Mods","Wereld","Config","Bestanden"),
    "PL": ("Konsola","Suwaki","Discord","Dostęp","Kopie","Mody","Świat","Opcje","Pliki"),
    "SV": ("Konsol","Reglage","Discord","Åtkomst","Backuper","Moddar","Värld","Konfig","Filer"),
    "NO": ("Konsoll","Brytere","Discord","Tilgang","Backups","Mods","Verden","Konfig","Filer"),
    "DA": ("Konsol","Kontrol","Discord","Adgang","Backups","Mods","Verden","Konfig","Files"),
    "FI": ("Konsoli","Säätimet","Discord","Pääsy","Varmuusk.","Modit","Maailma","Asetukset","Files"),
    "TR": ("Konsol","Ayarlar","Discord","Erişim","Yedekler","Modlar","Dünya","Yapıland.","Files"),
    "RU": ("Консоль","Слайдеры","Discord","Доступ","Бэкапы","Моды","Мир","Конфиг","Files"),
    "UK": ("Консоль","Слайдери","Discord","Доступ","Бекапи","Моди","Світ","Конфіг","Files"),
    "JA": ("コンソール","設定バー","Discord","アクセス","バックアップ","アドオン","ワールド","構成","Files"),
    "KO": ("콘솔","슬라이더","Discord","접근제어","백업","애드온","월드","설정","Files"),
    "ZH": ("控制台","滑块设置","Discord","权限雷达","备份","模组中心","世界","配置","Files"),
    "HI": ("कंसोल","स्लाइडर","Discord","एक्सेस","बैकअप","मॉड्स","वर्ल्ड","कॉन्फ़िग","Files"),
    "AR": ("الطرفية","التحكم","ديسكورد","الوصول","النسخ","الإضافات","العالم","الإعدادات","Files"),
    "VI": ("Bảng lệnh","Thanh trượt","Discord","Truy cập","Sao lưu","Mod","Thế giới","Cấu hình","Files"),
    "ID": ("Konsol","Kontrol","Discord","Akses","Cadangan","Mod","Dunia","Konfig","Files"),
    "CS": ("Konzole","Posuvníky","Discord","Přístup","Zálohy","Módy","Svět","Konfig","Files"),
    "RO": ("Consolă","Glisoare","Discord","Acces","Backup","Moduri","Lume","Config","Files"),
}

UI_STR = {
    "EN": ("Start","Stop","Online","Day","Clear","Save All","Players","SERVER AUTOMATION & PERFORMANCE","DISCORD WEBHOOK & REMOTE TERMINAL","PLAYER ACCESS & LIVE RADAR","WORLD SNAPSHOTS & BACKUPS","+ Create Backup","WORLD SEED, GAMEMODE & DIFFICULTY","SERVER PROPERTIES & SETTINGS","Save All Settings"),
    "ES": ("Iniciar","Parar","En línea","Día","Despejar","Guardar","Jugadores","AUTOMATIZACIÓN Y RENDIMIENTO","WEBHOOK DE DISCORD Y TERMINAL !CMD","ACCESO DE JUGADORES Y RADAR","COPIAS DE SEGURIDAD DEL MUNDO","+ Crear Copia","SEMILLA, MODO Y DIFICULTAD","PROPIEDADES DEL SERVIDOR","Guardar Todo"),
    "FR": ("Démarrer","Arrêter","En ligne","Jour","Clair","Sauver","Joueurs","AUTOMATISATION ET PERFORMANCES","WEBHOOK DISCORD ET TERMINAL !CMD","ACCÈS JOUEURS ET RADAR","SAUVEGARDES DU MONDE","+ Créer Backup","GRAINE, MODE ET DIFFICULTÉ","PROPRIÉTÉS DU SERVEUR","Tout Sauvegarder"),
    "DE": ("Starten","Stopp","Online","Tag","Klar","Speichern","Spieler","SERVER-AUTOMATION & LEISTUNG","DISCORD-WEBHOOK & !CMD-TERMINAL","SPIELERZUGRIFF & LIVE-RADAR","WELT-BACKUPS & SNAPSHOTS","+ Backup erstellen","WELT-SEED, SPIELMODUS & SCHWIERIGKEIT","SERVER-EIGENSCHAFTEN","Alle Speichern"),
    "PT": ("Iniciar","Parar","Online","Dia","Limpar","Salvar","Jogadores","AUTOMAÇÃO E DESEMPENHO","WEBHOOK DISCORD E TERMINAL !CMD","ACESSO E RADAR AO VIVO","BACKUPS DO MUNDO","+ Criar Backup","SEMENTE, MODO E DIFICULDADE","PROPRIEDADES DO SERVIDOR","Salvar Tudo"),
    "IT": ("Avvia","Ferma","Online","Giorno","Sereno","Salva","Giocatori","AUTOMAZIONE E PRESTAZIONI","WEBHOOK DISCORD E TERMINALE !CMD","ACCESSO GIOCATORI E RADAR","BACKUP DEL MONDO","+ Crea Backup","SEME, MODALITÀ E DIFFICOLTÀ","PROPRIETÀ DEL SERVER","Salva Tutto"),
    "NL": ("Start","Stop","Online","Dag","Helder","Opslaan","Spelers","AUTOMATISERING & PRESTATIES","DISCORD WEBHOOK & !CMD TERMINAL","SPELERSTOEGANG & LIVE RADAR","WERELD BACK-UPS","+ Nieuwe Back-up","WERELD SEED & SPELMODUS","SERVER EIGENSCHAPPEN","Alles Opslaan"),
    "PL": ("Start","Stop","Online","Dzień","Pogoda","Zapisz","Gracze","AUTOMATYZACJA I WYDAJNOŚĆ","DISCORD WEBHOOK I TERMINAL !CMD","DOSTĘP GRACZY I RADAR","KOPIE ZAPASOWE ŚWIATA","+ Utwórz Kopię","ZIARNO ŚWIATA I TRYB GRY","USTAWIENIA SERWERA","Zapisz Wszystko"),
    "SV": ("Starta","Stopp","Online","Dag","Klart","Spara","Spelare","AUTOMATION & PRESTANDA","DISCORD WEBHOOK & !CMD TERMINAL","SPELARÅTKOMST & RADAR","VÄRLDSBACKUPS","+ Skapa Backup","VÄRLDSFRÖ & SPELLÄGE","SERVERINSTÄLLNINGAR","Spara Allt"),
    "NO": ("Start","Stopp","Pålogget","Dag","Klart","Lagre","Spillere","AUTOMATISERING OG YTELSE","DISCORD WEBHOOK & !CMD TERMINAL","SPILLERTILGANG OG RADAR","VERDENSBACKUPS","+ Lag Backup","VERDENSFRØ OG SPILLMODUS","SERVERINNSTILLINGER","Lagre Alt"),
    "DA": ("Start","Stop","Online","Dag","Klart","Gem","Spillere","AUTOMATION OG YDEEVNE","DISCORD WEBHOOK & !CMD TERMINAL","SPILLERADGANG OG RADAR","VERDENSBACKUPS","+ Opret Backup","VERDENSFRØ OG SPILTILSTAND","SERVERINDSTILLINGER","Gem Alt"),
    "FI": ("Käynnistä","Pysäytä","Paikalla","Päivä","Selkeä","Tallenna","Pelaajat","AUTOMAATIO JA SUORITUSKYKY","DISCORD WEBHOOK & !CMD PÄÄTE","PELAAJIEN PÄÄSY JA TUTKA","MAAILMAN VARMUUSKOPIOT","+ Luo Kopio","MAAILMAN SIEMEN JA PELITILA","PALVELIMEN ASETUKSET","Tallenna Kaikki"),
    "TR": ("Başlat","Durdur","Çevrimiçi","Gündüz","Açık","Kaydet","Oyuncular","SUNUCU OTOMASYONU VE PERFORMANS","DISCORD WEBHOOK VE !CMD TERMİNALİ","OYUNCU ERİŞİMİ VE RADAR","DÜNYA YEDEKLERİ","+ Yedek Oluştur","DÜNYA TOHUMU VE OYUN MODU","SUNUCU ÖZELLİKLERİ","Tümünü Kaydet"),
    "RU": ("Старт","Стоп","В сети","День","Ясно","Сохранить","Игроки","АВТОМАТИЗАЦИЯ И ПРОИЗВОДИТЕЛЬНОСТЬ","DISCORD WEBHOOK И ТЕРМИНАЛ !CMD","ДОСТУП ИГРОКОВ И РАДАР","РЕЗЕРВНЫЕ КОПИИ МИРА","+ Создать бэкап","СИД МИРА, РЕЖИМ И СЛОЖНОСТЬ","НАСТРОЙКИ СЕРВЕРА","Сохранить всё"),
    "UK": ("Старт","Стоп","В мережі","День","Ясно","Зберегти","Гравці","АВТОМАТИЗАЦІЯ ТА ПРОДУКТИВНІСТЬ","DISCORD WEBHOOK ТА ТЕРМІНАЛ !CMD","ДОСТУП ГРАВЦІВ ТА РАДАР","РЕЗЕРВНІ КОПІЇ СВІТУ","+ Створити бекап","СІД СВІТУ, РЕЖИМ ТА СКЛАДНІСТЬ","НАЛАШТУВАННЯ СЕРВЕРА","Зберегти все"),
    "JA": ("開始","停止","オンライン","昼","快晴","保存","プレイヤー","サーバー自動化とパフォーマンス","DISCORD 連携 & !CMD ターミナル","アクセス管理とライブレーダー","ワールドバックアップ","+ バックアップ作成","シード値・ゲームモード・難易度","サーバープロパティ設定","すべて保存"),
    "KO": ("시작","중지","온라인","낮","맑음","저장","플레이어","서버 자동화 및 성능","DISCORD 웹훅 및 !CMD 터미널","플레이어 접근 및 레이더","월드 백업 및 스냅샷","+ 백업 생성","월드 시드, 게임모드 및 난이도","서버 속성 및 설정","모두 저장"),
    "ZH": ("启动","停止","在线","白天","晴朗","保存","玩家","服务器自动化与性能","DISCORD 机器人与 !CMD 终端","玩家权限与实时雷达","世界快照与备份","+ 创建备份","世界种子、模式与难度","服务器属性与设置","保存全部设置"),
    "HI": ("शुरू","रोकें","ऑनलाइन","दिन","साफ़","सहेजें","खिलाड़ी","सर्वर ऑटोमेशन और प्रदर्शन","DISCORD वेबहुक और !CMD टर्मिनल","खिलाड़ी एक्सेस और लाइव रडार","वर्ल्ड बैकअप","+ बैकअप बनाएं","वर्ल्ड सीड और गेममोड","सर्वर प्रॉपर्टीज","सभी सहेजें"),
    "AR": ("تشغيل","إيقاف","متصل","نهار","صحو","حفظ","اللاعبون","أتمتة الخادم والأداء","ربط ديسكورد وطرفية !CMD","صلاحيات اللاعبين والرادار","النسخ الاحتياطية للعالم","+ إنشاء نسخة","بذرة العالم ووضع اللعب","إعدادات الخادم","حفظ الكل"),
    "VI": ("Chạy","Dừng","Trực tuyến","Ngày","Quang đãng","Lưu","Người chơi","TỰ ĐỘNG HÓA & HIỆU NĂNG","DISCORD WEBHOOK & LỆNH !CMD","QUYỀN TRUY CẬP & RADAR","SAO LƯU THẾ GIỚI","+ Tạo bản sao lưu","HẠT GIỐNG & CHẾ ĐỘ CHƠI","CẤU HÌNH MÁY CHỦ","Lưu tất cả"),
    "ID": ("Mulai","Stop","Online","Siang","Cerah","Simpan","Pemain","OTOMASI & PERFORMA SERVER","DISCORD WEBHOOK & TERMINAL !CMD","AKSES PEMAIN & RADAR","CADANGAN DUNIA","+ Buat Cadangan","SEED DUNIA & MODE GAME","PROPERTI SERVER","Simpan Semua"),
    "CS": ("Start","Stop","Online","Den","Jasno","Uložit","Hráči","AUTOMATIZACE A VÝKON SERVERU","DISCORD WEBHOOK A !CMD TERMINÁL","PŘÍSTUP HRÁČŮ A RADAR","ZÁLOHY SVĚTA","+ Vytvořit zálohu","SEED SVĚTA A HERNÍ REŽIM","NASTAVENÍ SERVERU","Uložit vše"),
    "RO": ("Start","Stop","Online","Zi","Senin","Salvează","Jucători","AUTOMATIZARE ȘI PERFORMANȚĂ","DISCORD WEBHOOK ȘI TERMINAL !CMD","ACCES JUCĂTORI ȘI RADAR","BACKUP-URI LUME","+ Creează Backup","SEED LUME ȘI MOD DE JOC","PROPRIETĂȚI SERVER","Salvează Tot"),
}

AUTO_TR = {
    "ES": {"Update Engine":"Actualizar Motor","Off":"Apagado","Every 1h":"Cada 1h","Every 3h":"Cada 3h","Every 6h":"Cada 6h","Every 24h":"Cada 24h","Device Local IP:":"IP Local Dispositivo:","Xbox Local IP (Direct LAN Unicast):":"IP Local Xbox (LAN Directa):","Get Xbox Broadcast":"Obtener Xbox Broadcast","Auto-Crash Watchdog":"Vigilante Anti-Crashes","Allowlist Whitelist":"Lista Blanca","Xbox Live Auth (online-mode)":"Auth Xbox Live","Xbox Friends Broadcast":"Difusi\u00f3n Amigos Xbox","Whitelist Player":"A\u00f1adir a Allowlist","Op Player":"Dar Op","Scan Coordinates":"Escanear Coordenadas","TP All to Coordinates":"TP Todos","Save & Send Test":"Guardar y Probar","Import .mcaddon / .mcpack":"Importar Add-On","Save World Seed":"Guardar Semilla","Keep Inventory":"Mantener Inventario","Mob Griefing":"Da\u00f1o de Mobs","Fire Spread":"Propagaci\u00f3n Fuego","Natural Regen":"Regeneraci\u00f3n Natural","Show Coordinates":"Mostrar Coordenadas","Daylight Cycle":"Ciclo D\u00eda/Noche","Weather Cycle":"Ciclo del Clima","World Type:":"Tipo de Mundo:","Generate New World":"Generar Mundo Nuevo","Check UDP 19132":"Comprobar UDP 19132","Copy DNS":"Copiar DNS","Copy LAN IP":"Copiar IP LAN","XBOX & LAN DIRECT CONNECT":"CONEXI\u00d3N DIRECTA XBOX Y LAN","LAN Broadcast":"Red LAN","Server Name":"Nombre del Servidor","IPv4 Port":"Puerto IPv4","IPv6 Port":"Puerto IPv6","Tick Distance (4-12)":"Distancia Tick (4-12)","Server Threads":"Hilos Servidor","Compression Bytes":"Bytes Compresi\u00f3n","Join Role:":"Rol:","Movement:":"Movimiento:","Chat:":"Chat:","Force Gamemode":"Forzar Modo","Player vs Player (PvP)":"PvP","Spawn Hostile Mobs":"Mobs Hostiles","Enable Command Blocks":"Bloques Comandos","Max Players":"M\u00e1x. Jugadores","View Distance":"Distancia Visi\u00f3n","Disk Free":"Disco Libre"},
    "FR": {"Update Engine":"Mettre \u00e0 jour","Off":"D\u00e9sactiv\u00e9","Every 1h":"Toutes les 1h","Every 3h":"Toutes les 3h","Every 6h":"Toutes les 6h","Every 24h":"Toutes les 24h","Device Local IP:":"IP Locale Appareil:","Xbox Local IP (Direct LAN Unicast):":"IP Locale Xbox:","Get Xbox Broadcast":"Obtenir Xbox Broadcast","Auto-Crash Watchdog":"Anti-Crash","Allowlist Whitelist":"Liste Blanche","Xbox Live Auth (online-mode)":"Auth Xbox Live","Xbox Friends Broadcast":"Diffusion Amis Xbox","Whitelist Player":"Ajouter Allowlist","Op Player":"Mettre Op","Scan Coordinates":"Scanner Coords","TP All to Coordinates":"TP Tous","Save & Send Test":"Sauver & Tester","Import .mcaddon / .mcpack":"Importer Add-On","Save World Seed":"Sauver Graine","Keep Inventory":"Garder Inventaire","Mob Griefing":"Grief Mobs","Fire Spread":"Propagation Feu","Natural Regen":"R\u00e9g\u00e9n. Naturelle","Show Coordinates":"Afficher Coords","Daylight Cycle":"Cycle Jour/Nuit","Weather Cycle":"Cycle M\u00e9t\u00e9o","World Type:":"Type de Monde:","Generate New World":"Nouveau Monde","Check UDP 19132":"V\u00e9rifier UDP 19132","Copy DNS":"Copier DNS","Copy LAN IP":"Copier IP LAN","XBOX & LAN DIRECT CONNECT":"CONNEXION XBOX & LAN","LAN Broadcast":"R\u00e9seau LAN","Server Name":"Nom du Serveur","IPv4 Port":"Port IPv4","IPv6 Port":"Port IPv6","Tick Distance (4-12)":"Distance Tick","Server Threads":"Threads Serveur","Compression Bytes":"Compression","Join Role:":"R\u00f4le:","Movement:":"Mouvement:","Chat:":"Chat:","Force Gamemode":"Forcer Mode","Player vs Player (PvP)":"PvP","Spawn Hostile Mobs":"Monstres","Enable Command Blocks":"Blocs Commande","Max Players":"Joueurs Max","View Distance":"Distance Affichage","Disk Free":"Disque Libre"},
    "DE": {"Update Engine":"Engine-Update","Off":"Aus","Every 1h":"Alle 1 Std.","Every 3h":"Alle 3 Std.","Every 6h":"Alle 6 Std.","Every 24h":"Alle 24 Std.","Device Local IP:":"Lokale Ger\u00e4te-IP:","Xbox Local IP (Direct LAN Unicast):":"Lokale Xbox-IP:","Get Xbox Broadcast":"Xbox Broadcast holen","Auto-Crash Watchdog":"Absturz-W\u00e4chter","Allowlist Whitelist":"Whitelist","Xbox Live Auth (online-mode)":"Xbox Live Auth","Xbox Friends Broadcast":"Xbox-Freunde-Broadcast","Whitelist Player":"Spieler whitelisten","Op Player":"Spieler Op geben","Scan Coordinates":"Coords scannen","TP All to Coordinates":"Alle TP","Save & Send Test":"Speichern & Testen","Import .mcaddon / .mcpack":"Add-On importieren","Save World Seed":"Seed speichern","Keep Inventory":"Inventar behalten","Mob Griefing":"Mob-Griefing","Fire Spread":"Feuerausbreitung","Natural Regen":"Nat\u00fcrliche Regen.","Show Coordinates":"Coords zeigen","Daylight Cycle":"Tag/Nacht-Zyklus","Weather Cycle":"Wetterzyklus","World Type:":"Welttyp:","Generate New World":"Neue Welt","Check UDP 19132":"UDP 19132 pr\u00fcfen","Copy DNS":"DNS kopieren","Copy LAN IP":"LAN-IP kopieren","XBOX & LAN DIRECT CONNECT":"XBOX & LAN DIREKT","LAN Broadcast":"LAN-Modus","Server Name":"Servername","IPv4 Port":"IPv4-Port","IPv6 Port":"IPv6-Port","Tick Distance (4-12)":"Tick-Distanz","Server Threads":"Server-Threads","Compression Bytes":"Komprimierung","Join Role:":"Rolle:","Movement:":"Bewegung:","Chat:":"Chat:","Force Gamemode":"Modus erzwingen","Player vs Player (PvP)":"PvP","Spawn Hostile Mobs":"Monster spawnen","Enable Command Blocks":"Befehlsbl\u00f6cke","Max Players":"Max. Spieler","View Distance":"Sichtweite","Disk Free":"Freier Speicher"},
    "RU": {"Update Engine":"\u041e\u0431\u043d\u043e\u0432\u0438\u0442\u044c \u044f\u0434\u0440\u043e","Off":"\u0412\u044b\u043a\u043b","Every 1h":"1\u0447","Every 3h":"3\u0447","Every 6h":"6\u0447","Every 24h":"24\u0447","Keep Inventory":"\u0421\u043e\u0445\u0440. \u0438\u043d\u0432\u0435\u043d\u0442\u0430\u0440\u044c","Mob Griefing":"\u0413\u0440\u0438\u0444 \u043c\u043e\u0431\u043e\u0432","Show Coordinates":"\u041a\u043e\u043e\u0440\u0434\u0438\u043d\u0430\u0442\u044b","Max Players":"\u041c\u0430\u043a\u0441. \u0438\u0433\u0440\u043e\u043a\u043e\u0432","View Distance":"\u0414\u0430\u043b\u044c\u043d\u043e\u0441\u0442\u044c","Disk Free":"\u0421\u0432\u043e\u0431\u043e\u0434\u043d\u043e"},
    "JA": {"Update Engine":"\u30b5\u30fc\u30d0\u30fc\u66f4\u65b0","Off":"\u30aa\u30d5","Every 1h":"1\u6642\u9593","Every 3h":"3\u6642\u9593","Every 6h":"6\u6642\u9593","Every 24h":"24\u6642\u9593","Keep Inventory":"\u30a4\u30f3\u30d9\u30f3\u30c8\u30ea\u4fdd\u6301","Show Coordinates":"\u5ea7\u6a19\u8868\u793a","Max Players":"\u6700\u5927\u4eba\u6570","View Distance":"\u63cf\u753b\u8ddd\u96e2","Disk Free":"\u7a7a\u304d\u5bb9\u91cf"},
    "KO": {"Update Engine":"\uc5d4\uc9c4 \uc5c5\ub370\uc774\ud2b8","Off":"\ub04c","Every 1h":"1\uc2dc\uac04","Every 3h":"3\uc2dc\uac04","Every 6h":"6\uc2dc\uac04","Every 24h":"24\uc2dc\uac04","Keep Inventory":"\uc778\ubca4\ud1a0\ub9ac \uc720\uc9c0","Show Coordinates":"\uc88c\ud45c \ud45c\uc2dc","Max Players":"\ucd5c\ub300 \uc778\uc6d0","View Distance":"\uc2dc\uc57c \uac70\ub9ac","Disk Free":"\ub0a8\uc740 \uc6a9\ub7c9"},
    "ZH": {"Update Engine":"\u66f4\u65b0\u670d\u52a1\u7aef","Off":"\u5173\u95ed","Every 1h":"1\u5c0f\u65f6","Every 3h":"3\u5c0f\u65f6","Every 6h":"6\u5c0f\u65f6","Every 24h":"24\u5c0f\u65f6","Keep Inventory":"\u6b7b\u4ea1\u4e0d\u6389\u843d","Show Coordinates":"\u663e\u793a\u5750\u6807","Max Players":"\u6700\u5927\u4eba\u6570","View Distance":"\u89c6\u8ddd","Disk Free":"\u53ef\u7528\u7a7a\u95f4"}
}

# ----------------------------------------------------------------------------- Tk widgets
def make_rr(w, h, r, fill, bg, outline=None, ow=0):
    k = (w, h, r, fill, bg, outline, ow)
    if k in _CACHE: return _CACHE[k]
    S = 4; im = Image.new("RGBA", (w*S, h*S), bg); d = ImageDraw.Draw(im)
    d.rounded_rectangle([ow*S//2, ow*S//2, w*S-ow*S//2-1, h*S-ow*S//2-1], radius=r*S, fill=fill, outline=outline, width=ow*S)
    buf = io.BytesIO(); im.resize((w, h), Image.LANCZOS).save(buf, format="PNG")
    p = tk.PhotoImage(data=buf.getvalue()); _CACHE[k] = p; return p

class RoundedEntry(tk.Canvas):
    def __init__(self, master, textvariable=None, show="", w=420, h=36, bg="#030305", parent_bg="#0d0f14", fg="#00f5d4", border="#1e2433"):
        super().__init__(master, width=w, height=h, bg=parent_bg, highlightthickness=0, bd=0)
        self.img = make_rr(w, h, 12, bg, parent_bg, border, 1); self.create_image(0, 0, anchor="nw", image=self.img)
        self.ent = tk.Entry(self, textvariable=textvariable, show=show, bg=bg, fg=fg, insertbackground="white", font=("Monospace", 10), bd=0, highlightthickness=0)
        self.create_window(12, h//2, anchor="w", window=self.ent, width=w-24)

def _hex_lerp(c1, c2, t):
    a = [int(c1[i:i+2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i+2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{int(a[i]+(b[i]-a[i])*t):02x}" for i in range(3))

class PillSelect(tk.Canvas):
    def __init__(self, master, var, values, cmd=None, w=118, h=30, bg="#161922", fg="#e2e8f0", parent_bg="#0d0f14", border="#1e2433"):
        super().__init__(master, width=w, height=h, bg=parent_bg, highlightthickness=0, bd=0, cursor="hand2")
        self.var, self.vals, self.cmd, self.w, self.h, self.bg, self.fg, self.pbg, self.brd = var, values, cmd, w, h, bg, fg, parent_bg, border
        self._ht = 0.0
        self.bind("<Enter>", lambda _: self._anim_h(1.0))
        self.bind("<Leave>", lambda _: self._anim_h(0.0))
        self.bind("<Button-1>", self._pop); self._draw()
    def _anim_h(self, target):
        try:
            if abs(self._ht - target) < 0.08: self._ht = target; self._draw(); return
            self._ht += (target - self._ht) * 0.35; self._draw(); self.after(16, lambda: self._anim_h(target))
        except tk.TclError: pass
    def _draw(self):
        self.delete("all")
        cur_bg = _hex_lerp(self.bg, "#242b3d", self._ht)
        cur_brd = _hex_lerp(self.brd, "#00f5d4", self._ht)
        self.img = make_rr(self.w, self.h, self.h//2, cur_bg, self.pbg, cur_brd, 1)
        self.create_image(0, 0, anchor="nw", image=self.img)
        self.create_text(12, self.h//2, anchor="w", text=self.var.get(), fill=self.fg, font=("Sans", 8, "bold"))
        self.create_text(self.w-12, self.h//2, anchor="e", text="▾", fill="#00f5d4" if self._ht > 0.5 else "#94a3b8", font=("Sans", 8, "bold"))
    def _pick(self, val):
        self.var.set(val); self._draw()
        if self.cmd: self.cmd(val)
    def _pop(self, _):
        m = tk.Menu(self, tearoff=0, bg="#0d0f14", fg="#e2e8f0", activebackground="#00f5d4", activeforeground="#050507", bd=0)
        for v in self.vals: m.add_command(label=v, command=lambda val=v: self._pick(val))
        try: m.tk_popup(self.winfo_rootx(), self.winfo_rooty() + self.h + 4)
        finally: m.grab_release()

class PillButton(tk.Canvas):
    def __init__(self, master, text="", command=None, bg="#1e293b", fg="#ffffff", w=120, h=30, parent_bg="#0d0f14"):
        super().__init__(master, width=w, height=h, bg=parent_bg, highlightthickness=0, bd=0, cursor="hand2")
        self.txt, self.cmd, self.bg, self.fg, self.w, self.h, self.pbg = text, command, bg, fg, w, h, parent_bg
        self._ht, self._pt = 0.0, 0.0
        self.bind("<Enter>", lambda _: self._anim(1.0, self._pt))
        self.bind("<Leave>", lambda _: self._anim(0.0, 0.0))
        self.bind("<ButtonPress-1>", lambda _: self._anim(self._ht, 1.0))
        self.bind("<ButtonRelease-1>", self._release)
        self._draw()
    def _release(self, _):
        self._anim(self._ht, 0.0)
        if self.cmd: self.cmd()
    def _anim(self, th, tp):
        try:
            if abs(self._ht - th) < 0.08 and abs(self._pt - tp) < 0.08:
                self._ht, self._pt = th, tp; self._draw(); return
            self._ht += (th - self._ht) * 0.35; self._pt += (tp - self._pt) * 0.5; self._draw()
            self.after(16, lambda: self._anim(th, tp))
        except tk.TclError: pass
    def _draw(self):
        self.delete("all")
        c = _hex_lerp(self.bg, "#ffffff", 0.16 * self._ht)
        if self._pt > 0.1: c = _hex_lerp(c, "#050507", 0.25 * self._pt)
        dy = int(round(self._pt * 1.5))
        self.img = make_rr(self.w, self.h, self.h//2, c, self.pbg)
        self.create_image(0, dy, anchor="nw", image=self.img)
        self.create_text(self.w//2, self.h//2 + dy, text=self.txt, fill=self.fg, font=("Sans", 8, "bold"))

class SlideSwitch(tk.Canvas):
    def __init__(self, master, initial=False, command=None, on_col="#00f5d4", bg_col="#0d0f14"):
        super().__init__(master, width=50, height=24, bg=bg_col, highlightthickness=0, bd=0, cursor="hand2")
        self.state, self.cmd, self.on_col, self.bg_col = bool(initial), command, on_col, bg_col
        self.pos = 27.0 if self.state else 3.0; self.bind("<Button-1>", self.toggle); self._draw()
    def toggle(self, _=None):
        self.state = not self.state; self._anim(27.0 if self.state else 3.0)
        if self.cmd: self.cmd(self.state)
    def _anim(self, t):
        try:
            if abs(self.pos - t) < 1.2: self.pos = t; self._draw(); return
            self.pos += (t - self.pos) * 0.42; self._draw(); self.after(14, lambda: self._anim(t))
        except tk.TclError: pass   # widget was destroyed by a theme/language rebuild
    def _draw(self):
        self.delete("all")
        self.create_image(0, 0, anchor="nw", image=make_rr(50, 24, 12, self.on_col if self.state else "#1e293b", self.bg_col))
        self.create_image(int(self.pos), 3, anchor="nw", image=make_rr(18, 18, 9, "#050507" if self.state else "#f8fafc", self.on_col if self.state else "#1e293b"))

class SlideSlider(tk.Canvas):
    """on_change fires while dragging (label updates); on_done fires once on release (file writes)."""
    def __init__(self, master, lo=2, hi=64, initial=10, on_change=None, on_done=None, col="#00f5d4", bg_col="#0d0f14"):
        super().__init__(master, width=260, height=26, bg=bg_col, highlightthickness=0, bd=0, cursor="hand2")
        self.lo, self.hi, self.val, self.ch, self.done, self.col, self.bg_col = lo, hi, max(lo, min(hi, initial)), on_change, on_done, col, bg_col
        self.bind("<Button-1>", self._drag); self.bind("<B1-Motion>", self._drag); self.bind("<ButtonRelease-1>", lambda e: self.done and self.done(self.val)); self._draw()
    def _drag(self, e):
        pct = max(0.0, min(1.0, (e.x - 13) / 234.0)); self.val = int(round(self.lo + pct * (self.hi - self.lo))); self._draw()
        if self.ch: self.ch(self.val)
    def _draw(self):
        self.delete("all"); pct = (self.val - self.lo) / max(1, (self.hi - self.lo)); kx = int(13 + pct * 234)
        self.create_image(10, 10, anchor="nw", image=make_rr(240, 6, 3, "#1e293b", self.bg_col))
        if kx > 13: self.create_image(10, 10, anchor="nw", image=make_rr(max(6, kx-10), 6, 3, self.col, self.bg_col))
        self.create_image(kx-8, 5, anchor="nw", image=make_rr(16, 16, 8, "#ffffff", self.bg_col, self.col, 2))

def make_card(parent, w=860, h=585, bg="#0d0f14", outer="#050507", border="#1e2433"):
    c = tk.Canvas(parent, width=w, height=h, bg=outer, highlightthickness=0, bd=0)
    c.bg_img = make_rr(w, h, 16, bg, outer, border, 1); c.create_image(0, 0, anchor="nw", image=c.bg_img)
    inner = tk.Frame(c, bg=bg); c.create_window(18, 16, anchor="nw", window=inner, width=w-36, height=h-32)
    return c, inner

# ----------------------------------------------------------------------------- main window
class BedrockForge:
    def __init__(self, r):
        self.r, self.q = r, queue.Queue()
        pc = load_pcfg()
        self.theme_v = tk.StringVar(value=pc.get("theme", "Cyber Teal") if pc.get("theme") in THEMES else "Cyber Teal")
        self.lang_v = tk.StringVar(value=pc.get("lang", "EN") if pc.get("lang") in LANGS else "EN")
        self.inst = pc.get("instance", "default") if pc.get("instance", "default") in list_instances() else "default"
        self.core = ServerCore(resolve_dir(self.inst), emit=lambda k, t="": self.q.put((k, t)))
        self.core.watchdog = pc.get("watchdog", True)
        self.lan_on, self.lan_state, self.web, self._pulse_ph = pc.get("lan_on", True), None, None, 0.0
        self.abak_v = tk.StringVar(value=pc.get("abak", "Off"))
        self.dc = {"hook": os.environ.get("BEDROCKFORGE_DISCORD_WEBHOOK", pc.get("dc_hook", "")), "tok": pc.get("dc_tok", ""), "chan": pc.get("dc_chan", ""),
                   "admins": pc.get("dc_admins", ""), "on": pc.get("dc_on", False)}
        self.dc_vars = {k: tk.StringVar(value=self.dc[k]) for k in ("hook", "tok", "chan", "admins")}
        self.lan_ip_v = tk.StringVar(value=pc.get("lan_ip", ""))
        self.xbox_ip_v = tk.StringVar(value=pc.get("xbox_ip", ""))
        self.discord = DiscordBridge(lambda: self.dc, lambda: self.core, lambda m: self.q.put(("log", m)))
        self.xbox = XboxBroadcast(lambda m: self.q.put(("log", m)))
        r.title(f"BedrockForge v{VERSION}"); r.geometry("1140x685")
        r.protocol("WM_DELETE_WINDOW", self.on_close)
        self._build_ui(); self.discord.start(); self._pump(); self._tick(); self._lan_loop(); self._abak_loop(); self._pulse_loop()

    # -- plumbing
    def _pulse_loop(self):
        try:
            self._pulse_ph += 0.25
            import math
            t = (math.sin(self._pulse_ph) + 1.0) * 0.5
            c = self.core
            if c.running and c.ready:
                self.st_lbl.config(fg=_hex_lerp("#059669", "#00ff87", t))
            elif c.running:
                self.st_lbl.config(fg=_hex_lerp("#b45309", "#fbbf24", t))
        except tk.TclError: pass
        self.r.after(70, self._pulse_loop)

    def _pump(self):
        try:
            for _ in range(300):
                kind, text = self.q.get_nowait()
                if kind == "log": self.log(text)
                elif kind == "state": self.refresh_status()
                elif kind == "event": self.discord.notify(event_message(text))
        except queue.Empty: pass
        self.r.after(100, self._pump)
    def _tick(self):
        self.refresh_status()
        try:
            free_gb = shutil.disk_usage(self.core.dir).free / (1024**3)
            mem = open("/proc/meminfo").read() if os.path.exists("/proc/meminfo") else ""
            mt = int(re.search(r"MemTotal:\s+(\d+)", mem).group(1)) // 1024 if "MemTotal:" in mem else 0
            ma = int(re.search(r"MemAvailable:\s+(\d+)", mem).group(1)) // 1024 if "MemAvailable:" in mem else 0
            self.sys_lbl.config(text=f"RAM: {max(0, mt-ma)}/{mt} MB used   •   {self.tr('Disk Free')}: {free_gb:.1f} GB")
        except Exception: pass
        self.r.after(1500, self._tick)
    AUTO_TR["PT"] = dict(AUTO_TR["ES"], **{"Update Engine":"Atualizar Motor","Off":"Desligado","Every 1h":"A cada 1h","Every 3h":"A cada 3h","Every 6h":"A cada 6h","Every 24h":"A cada 24h","Save & Send Test":"Salvar e Testar","Save World Seed":"Salvar Semente","Keep Inventory":"Manter Inventário","Generate New World":"Gerar Novo Mundo","Server Name":"Nome do Servidor","Max Players":"Máx. Jogadores","View Distance":"Distância Visão","Disk Free":"Disco Livre","Send":"Enviar","SERVER FILE MANAGER":"GERENCIADOR DE ARQUIVOS","New File":"Novo Arquivo","Folder":"Pasta","Root":"Raiz","Empty directory.":"Pasta vazia.","Edit":"Editar","Rename":"Renomear","Del":"Excluir","Save File":"Salvar Arquivo","Restore":"Restaurar","Delete":"Excluir","Survival":"Sobrevivência","Creative":"Criativo","Adventure":"Aventura"})
    AUTO_TR["IT"] = dict(AUTO_TR["ES"], **{"Update Engine":"Aggiorna Motore","Off":"Spento","Save & Send Test":"Salva e Testa","Keep Inventory":"Mantieni Inventario","Generate New World":"Nuovo Mondo","Server Name":"Nome Server","Max Players":"Giocatori Max","View Distance":"Distanza Visuale","Send":"Invia","SERVER FILE MANAGER":"GESTIONE FILE","New File":"Nuovo File","Folder":"Cartella","Root":"Radice","Edit":"Modifica","Rename":"Rinomina","Del":"Elimina","Save File":"Salva","Restore":"Ripristina","Delete":"Elimina","Survival":"Sopravvivenza","Creative":"Creativa","Adventure":"Avventura"})
    AUTO_TR["NL"] = dict(AUTO_TR["DE"], **{"Update Engine":"Engine Bijwerken","Off":"Uit","Save & Send Test":"Opslaan & Testen","Keep Inventory":"Inventaris Behouden","Generate New World":"Nieuwe Wereld","Server Name":"Servernaam","Max Players":"Max. Spelers","View Distance":"Zichtafstand","Send":"Verzenden","SERVER FILE MANAGER":"BESTANDSBEHEER","New File":"Nieuw Bestand","Folder":"Map","Root":"Hoofdmap","Edit":"Bewerken","Rename":"Hernoemen","Del":"Verw.","Save File":"Opslaan","Restore":"Herstellen","Delete":"Verwijderen","Survival":"Overleven","Creative":"Creatief","Adventure":"Avontuur"})
    AUTO_TR["PL"] = dict(AUTO_TR["ES"], **{"Update Engine":"Aktualizuj Silnik","Off":"Wył.","Save & Send Test":"Zapisz i Testuj","Keep Inventory":"Zachowaj Ekwipunek","Generate New World":"Nowy Świat","Server Name":"Nazwa Serwera","Max Players":"Maks. Graczy","View Distance":"Zasięg Widzenia","Send":"Wyślij","SERVER FILE MANAGER":"MENEDŻER PLIKÓW","New File":"Nowy Plik","Folder":"Folder","Root":"Główny","Edit":"Edytuj","Rename":"Zmień nazwę","Del":"Usuń","Save File":"Zapisz","Restore":"Przywróć","Delete":"Usuń","Survival":"Przetrwanie","Creative":"Kreatywny","Adventure":"Przygoda"})
    AUTO_TR["NO"] = dict(AUTO_TR["DE"], **{"Update Engine":"Oppdater motor","Off":"Av","Save & Send Test":"Lagre og send test","Keep Inventory":"Behold inventar","Generate New World":"Generer ny verden","Server Name":"Servernavn","Max Players":"Maks spillere","View Distance":"Synsavstand","Send":"Send","SERVER FILE MANAGER":"SERVER FILBEHANDLER","New File":"Ny fil","Folder":"Mappe","Root":"Rot","Edit":"Rediger","Rename":"Gi nytt navn","Del":"Slett","Save File":"Lagre fil","Restore":"Gjenopprett","Delete":"Slett","Survival":"Overlevelse","Creative":"Kreativ","Adventure":"Eventyr"})
    AUTO_TR["SV"] = dict(AUTO_TR["NO"], **{"Update Engine":"Uppdatera Motor","Off":"Av","Save & Send Test":"Spara & Testa","Keep Inventory":"Behåll Förråd","Generate New World":"Ny Värld","Server Name":"Servernamn","Max Players":"Max Spelare","View Distance":"Siktdistans","Send":"Skicka","SERVER FILE MANAGER":"FILHANTERARE","New File":"Ny Fil","Folder":"Mapp","Root":"Rot","Edit":"Redigera","Rename":"Byt namn","Del":"Ta bort","Save File":"Spara","Restore":"Återställ","Delete":"Ta bort","Survival":"Överlevnad","Creative":"Kreativ","Adventure":"Äventyr"})
    AUTO_TR["DA"] = dict(AUTO_TR["NO"], **{"Update Engine":"Opdater Motor","Off":"Fra","Save & Send Test":"Gem og Test","Keep Inventory":"Behold Inventar","Generate New World":"Ny Verden","Server Name":"Servernavn","Max Players":"Maks Spillere","View Distance":"Synsvidde","Send":"Send","SERVER FILE MANAGER":"FILHÅNDTERING","New File":"Ny Fil","Folder":"Mappe","Root":"Rod","Edit":"Rediger","Rename":"Omdøb","Del":"Slet","Save File":"Gem","Restore":"Gendan","Delete":"Slet","Survival":"Overlevelse","Creative":"Kreativ","Adventure":"Eventyr"})
    AUTO_TR["FI"] = dict(AUTO_TR["NO"], **{"Update Engine":"Päivitä Moottori","Off":"Pois","Save & Send Test":"Tallenna & Testaa","Keep Inventory":"Säilytä Tavaraluettelo","Generate New World":"Uusi Maailma","Server Name":"Palvelimen Nimi","Max Players":"Maks. Pelaajat","View Distance":"Näköetäisyys","Send":"Lähetä","SERVER FILE MANAGER":"TIEDOSTONHALLINTA","New File":"Uusi Tiedosto","Folder":"Kansio","Root":"Juuri","Edit":"Muokkaa","Rename":"Nimeä","Del":"Poista","Save File":"Tallenna","Restore":"Palauta","Delete":"Poista","Survival":"Selviytyminen","Creative":"Luova","Adventure":"Seikkailu"})
    AUTO_TR["TR"] = dict(AUTO_TR["ES"], **{"Update Engine":"Motoru Güncelle","Off":"Kapalı","Save & Send Test":"Kaydet ve Test Et","Keep Inventory":"Envanteri Koru","Generate New World":"Yeni Dünya","Server Name":"Sunucu Adı","Max Players":"Maks. Oyuncu","View Distance":"Görüş Mesafesi","Send":"Gönder","SERVER FILE MANAGER":"DOSYA YÖNETİCİSİ","New File":"Yeni Dosya","Folder":"Klasör","Root":"Kök","Edit":"Düzenle","Rename":"Yeniden Adlandır","Del":"Sil","Save File":"Kaydet","Restore":"Geri Yükle","Delete":"Sil","Survival":"Hayatta Kalma","Creative":"Yaratıcı","Adventure":"Macera"})
    AUTO_TR["UK"] = dict(AUTO_TR["RU"], **{"Update Engine":"Оновити Рушій","Off":"Вимк.","Save & Send Test":"Зберегти і Тест","Keep Inventory":"Зберегти Інвентар","Generate New World":"Новий Світ","Server Name":"Назва Сервера","Max Players":"Макс. Гравців","View Distance":"Дальність Огляду","Send":"Надіслати","SERVER FILE MANAGER":"ФАЙЛОВИЙ МЕНЕДЖЕР","New File":"Новий Файл","Folder":"Папка","Root":"Корінь","Edit":"Редагувати","Rename":"Перейменувати","Del":"Видалити","Save File":"Зберегти","Restore":"Відновити","Delete":"Видалити","Survival":"Виживання","Creative":"Творчість","Adventure":"Пригоди"})
    AUTO_TR["CS"] = dict(AUTO_TR["ES"], **{"Update Engine":"Aktualizovat Engine","Off":"Vyp.","Save & Send Test":"Uložit a Test","Keep Inventory":"Zachovat Inventář","Generate New World":"Nový Svět","Server Name":"Název Serveru","Max Players":"Max. Hráčů","View Distance":"Dohlednost","Send":"Odeslat","SERVER FILE MANAGER":"SPRÁVCE SOUBORŮ","New File":"Nový Soubor","Folder":"Složka","Root":"Kořen","Edit":"Upravit","Rename":"Přejmenovat","Del":"Smazat","Save File":"Uložit","Restore":"Obnovit","Delete":"Smazat","Survival":"Přežití","Creative":"Tvořivá","Adventure":"Dobrodružství"})
    AUTO_TR["RO"] = dict(AUTO_TR["ES"], **{"Update Engine":"Actualizează Motor","Off":"Oprit","Save & Send Test":"Salvează și Testează","Keep Inventory":"Păstrează Inventar","Generate New World":"Lume Nouă","Server Name":"Nume Server","Max Players":"Max. Jucători","View Distance":"Distanță Vizuală","Send":"Trimite","SERVER FILE MANAGER":"MANAGER FIȘIERE","New File":"Fișier Nou","Folder":"Folder","Root":"Rădăcină","Edit":"Editează","Rename":"Redenumește","Del":"Șterge","Save File":"Salvează","Restore":"Restaurează","Delete":"Șterge","Survival":"Supraviețuire","Creative":"Creativ","Adventure":"Aventură"})
    AUTO_TR["HI"] = {"Update Engine":"इंजन अपडेट","Off":"बंद","Save & Send Test":"सहेजें और जांचें","Keep Inventory":"इन्वेंटरी रखें","Generate New World":"नई दुनिया बनाएं","Server Name":"सर्वर का नाम","Max Players":"अधिकतम खिलाड़ी","View Distance":"दृश्य दूरी","Send":"भेजें","SERVER FILE MANAGER":"फ़ाइल प्रबंधक","New File":"नई फ़ाइल","Folder":"फ़ोल्डर","Root":"रूट","Edit":"संपादित करें","Rename":"नाम बदलें","Del":"हटाएं","Save File":"सहेजें","Restore":"पुनर्स्थापित करें","Delete":"हटाएं","Survival":"सर्वाइवल","Creative":"क्रिएटिव","Adventure":"एडवेंचर"}
    AUTO_TR["AR"] = {"Update Engine":"تحديث المحرك","Off":"إيقاف","Save & Send Test":"حفظ واختبار","Keep Inventory":"الاحتفاظ بالمخزون","Generate New World":"إنشاء عالم جديد","Server Name":"اسم الخادم","Max Players":"أقصى عدد لاعبين","View Distance":"مسافة الرؤية","Send":"إرسال","SERVER FILE MANAGER":"مدير الملفات","New File":"ملف جديد","Folder":"مجلد","Root":"الجذر","Edit":"تعديل","Rename":"إعادة تسمية","Del":"حذف","Save File":"حفظ","Restore":"استعادة","Delete":"حذف","Survival":"البقاء","Creative":"الإبداع","Adventure":"المغامرة"}
    AUTO_TR["VI"] = {"Update Engine":"Cập nhật Engine","Off":"Tắt","Save & Send Test":"Lưu & Thử","Keep Inventory":"Giữ Túi Đồ","Generate New World":"Tạo Thế Giới Mới","Server Name":"Tên Máy Chủ","Max Players":"Người Chơi Tối Đa","View Distance":"Tầm Nhìn","Send":"Gửi","SERVER FILE MANAGER":"QUẢN LÝ TỆP","New File":"Tệp Mới","Folder":"Thư Mục","Root":"Gốc","Edit":"Sửa","Rename":"Đổi Tên","Del":"Xóa","Save File":"Lưu Tệp","Restore":"Khôi Phục","Delete":"Xóa","Survival":"Sinh Tồn","Creative":"Sáng Tạo","Adventure":"Phiêu Lưu"}
    AUTO_TR["ID"] = {"Update Engine":"Perbarui Engine","Off":"Mati","Save & Send Test":"Simpan & Tes","Keep Inventory":"Simpan Inventaris","Generate New World":"Buat Dunia Baru","Server Name":"Nama Server","Max Players":"Maks. Pemain","View Distance":"Jarak Pandang","Send":"Kirim","SERVER FILE MANAGER":"MANAJER FILE","New File":"File Baru","Folder":"Folder","Root":"Root","Edit":"Edit","Rename":"Ubah Nama","Del":"Hapus","Save File":"Simpan","Restore":"Pulihkan","Delete":"Hapus","Survival":"Survival","Creative":"Kreatif","Adventure":"Petualangan"}
    for _c, _fm in [("RU",{"Send":"Отправить","SERVER FILE MANAGER":"ФАЙЛОВЫЙ МЕНЕДЖЕР","New File":"Новый файл","Folder":"Папка","Root":"Корень","Edit":"Изменить","Rename":"Переименовать","Del":"Удалить","Save File":"Сохранить","Restore":"Восстановить","Delete":"Удалить"}),("JA",{"Send":"送信","SERVER FILE MANAGER":"ファイル管理","New File":"新規ファイル","Folder":"フォルダ","Root":"ルート","Edit":"編集","Rename":"名前変更","Del":"削除","Save File":"保存","Restore":"復元","Delete":"削除"}),("KO",{"Send":"전송","SERVER FILE MANAGER":"파일 관리자","New File":"새 파일","Folder":"폴더","Root":"루트","Edit":"편집","Rename":"이름 변경","Del":"삭제","Save File":"저장","Restore":"복원","Delete":"삭제"}),("ZH",{"Send":"发送","SERVER FILE MANAGER":"文件管理器","New File":"新建文件","Folder":"文件夹","Root":"根目录","Edit":"编辑","Rename":"重命名","Del":"删除","Save File":"保存","Restore":"恢复","Delete":"删除"})]: AUTO_TR[_c].update(_fm)
    AUTO_TR["NO"].update({"Discord Live Bridge":"Discord Live-bro","Allow Cheats":"Tillat juks","Device Local IP:":"Enhetens lokale IP:","Xbox Local IP (Direct LAN Unicast):":"Xbox lokal IP:","Get Xbox Broadcast":"Hent Xbox Broadcast","Auto-Crash Watchdog":"Auto-krasj vakt","Allowlist Whitelist":"Hviteliste","Xbox Live Auth (online-mode)":"Xbox Live-autentisering","Xbox Friends Broadcast":"Xbox-venner kringkasting","Whitelist Player":"Hvitelist spiller","Op Player":"Gi Op til spiller","Scan Coordinates":"Skann koordinater","TP All to Coordinates":"TP alle","Import .mcaddon / .mcpack":"Importer Add-On","Save World Seed":"Lagre verdensfrø","Mob Griefing":"Mob-ødeleggelse","Fire Spread":"Brannspredning","Natural Regen":"Naturlig regen.","Show Coordinates":"Vis koordinater","Daylight Cycle":"Dagslyssyklus","Weather Cycle":"Værsyklus","World Type:":"Verdenstype:","Check UDP 19132":"Sjekk UDP 19132","Copy DNS":"Kopier DNS","Copy LAN IP":"Kopier LAN-IP","XBOX & LAN DIRECT CONNECT":"XBOX & LAN DIREKTE","LAN Broadcast":"LAN-kringkasting","IPv4 Port":"IPv4-port","IPv6 Port":"IPv6-port","Tick Distance (4-12)":"Tick-avstand (4-12)","Server Threads":"Servertråder","Compression Bytes":"Komprimering","Join Role:":"Rolle:","Movement:":"Bevegelse:","Chat:":"Chat:","Force Gamemode":"Tving spillmodus","Player vs Player (PvP)":"PvP","Spawn Hostile Mobs":"Fiendtlige mobs","Enable Command Blocks":"Kommandoblokker","Disk Free":"Ledig disk","Send ➤":"Send ➤","+ New File":"+ Ny fil","+ Folder":"+ Mappe","Upload":"Last opp","Up":"Opp","Empty directory.":"Tom mappe.","Open":"Åpne","No backups yet — click + Create Backup above.":"Ingen sikkerhetskopier ennå."})
    for _c in ("SV","DA","FI"): AUTO_TR[_c].update({k:v for k,v in AUTO_TR["NO"].items() if k not in ("Update Engine","Off","Save & Send Test","Keep Inventory","Generate New World","Server Name","Max Players","View Distance","SERVER FILE MANAGER","Root","Edit","Rename","Del","Save File","Restore","Delete")})
    AUTO_TR["ES"].update({"Discord Live Bridge":"Puente Discord","Allow Cheats":"Permitir trucos","Send ➤":"Enviar ➤","SERVER FILE MANAGER":"GESTOR DE ARCHIVOS","+ New File":"+ Nuevo archivo","+ Folder":"+ Carpeta","Upload":"Subir","Root":"Raíz","Up":"Subir","Empty directory.":"Carpeta vacía.","Open":"Abrir","Edit":"Editar","Rename":"Renombrar","Del":"Borrar","Save File":"Guardar","Restore":"Restaurar","Delete":"Eliminar","No backups yet — click + Create Backup above.":"Sin copias de seguridad aún."})
    AUTO_TR["FR"].update({"Discord Live Bridge":"Pont Discord","Allow Cheats":"Autoriser triches","Send ➤":"Envoyer ➤","SERVER FILE MANAGER":"GESTIONNAIRE DE FICHIERS","+ New File":"+ Nouveau fichier","+ Folder":"+ Dossier","Upload":"Importer","Root":"Racine","Up":"Haut","Empty directory.":"Dossier vide.","Open":"Ouvrir","Edit":"Modifier","Rename":"Renommer","Del":"Suppr","Save File":"Enregistrer","Restore":"Restaurer","Delete":"Supprimer","No backups yet — click + Create Backup above.":"Aucune sauvegarde."})
    AUTO_TR["DE"].update({"Discord Live Bridge":"Discord-Brücke","Allow Cheats":"Cheats erlauben","Send ➤":"Senden ➤","SERVER FILE MANAGER":"DATEIMANAGER","+ New File":"+ Neue Datei","+ Folder":"+ Ordner","Upload":"Hochladen","Root":"Stamm","Up":"Hoch","Empty directory.":"Leerer Ordner.","Open":"Öffnen","Edit":"Bearbeiten","Rename":"Umbenennen","Del":"Löschen","Save File":"Speichern","Restore":"Wiederherstellen","Delete":"Löschen","No backups yet — click + Create Backup above.":"Noch keine Backups."})
    for _c in ("PT","IT","PL","TR","CS","RO"): AUTO_TR[_c].update({k:v for k,v in AUTO_TR["ES"].items() if k in ("Discord Live Bridge","Allow Cheats","Send ➤","+ New File","+ Folder","Upload","Up","Empty directory.","Open","No backups yet — click + Create Backup above.")})
    AUTO_TR["NL"].update({k:v for k,v in AUTO_TR["DE"].items() if k in ("Discord Live Bridge","Allow Cheats","Send ➤","+ New File","+ Folder","Upload","Up","Empty directory.","Open","No backups yet — click + Create Backup above.")})
    for _c in ("UK","HI","AR","VI","ID","RU","JA","KO","ZH"): AUTO_TR[_c].update({"Send ➤":AUTO_TR[_c].get("Send","Send")+" ➤","+ New File":"+ "+AUTO_TR[_c].get("New File","New File"),"+ Folder":"+ "+AUTO_TR[_c].get("Folder","Folder")})
    def tr(self, s): return AUTO_TR.get(self.lang_v.get(), {}).get(s, s)
    def U(self): return UI_STR.get(self.lang_v.get(), UI_STR["EN"])
    def log(self, m):
        try:
            self.out.insert(tk.END, m + "\n")
            if int(self.out.index("end-1c").split(".")[0]) > 2000: self.out.delete("1.0", "500.0")
            self.out.see(tk.END)
        except tk.TclError: pass
    def refresh_status(self):
        try:
            c = self.core
            t, col = ("● ONLINE", "#00ff87") if c.running and c.ready else (("● STARTING", "#f59e0b") if c.running else ("● OFFLINE", "#f43f5e"))
            self.st_lbl.config(text=t, fg=col); self.stat_pill.config(text=f"{len(c.players)} {self.U()[2]}")
        except tk.TclError: pass
    def setp(self, k, v, note=True):
        err = validate_prop(k, v)
        if err: self.log(f"[Config] {k}: {err}"); return False
        if not set_prop(self.core.dir, k, v): self.log("[Config] server.properties not found - start the server once first"); return False
        self.log(f"[Config] {k}={v}" + (" (restart the server to apply)" if note and self.core.running else "")); return True
    def getp(self, k): return get_prop(self.core.dir, k)
    def cmd(self, c):
        if not self.core.send(c): self.log("[Info] Server isn't running - start it first")
    def in_thread(self, fn): threading.Thread(target=fn, daemon=True).start()

    # -- UI
    def _build_ui(self):
        for w in self.r.winfo_children(): w.destroy()
        BG, SIDE, CARD, ACC, BRD = THEMES[self.theme_v.get()]; self.C = (BG, SIDE, CARD, ACC, BRD); self.r.configure(bg=BG)
        U = self.U(); names = LANGS[self.lang_v.get()]
        self.side = tk.Frame(self.r, bg=SIDE, width=215); self.side.pack(side=tk.LEFT, fill=tk.Y); self.side.pack_propagate(False)
        brand = tk.Frame(self.side, bg=SIDE, pady=14, padx=14); brand.pack(fill=tk.X)
        for ip in (os.path.join(ROOT_DIR, "assets", "logo.png"), os.path.join(ROOT_DIR, "icon.png")):
            if os.path.exists(ip):
                try:
                    full = tk.PhotoImage(file=ip); self.r.iconphoto(True, full)
                    self.logo_img = full.subsample(max(1, full.width() // 32), max(1, full.height() // 32))
                    tk.Label(brand, image=self.logo_img, bg=SIDE).pack(side=tk.LEFT, padx=(0, 8))
                except tk.TclError: pass
                break
        tk.Label(brand, text="BEDROCKFORGE", fg=ACC, bg=SIDE, font=("Sans", 10, "bold")).pack(side=tk.LEFT)
        tk.Label(self.side, text=f"  v{VERSION} BETA", fg="#64748b", bg=SIDE, font=("Monospace", 8, "bold")).pack(anchor="w", padx=12, pady=(0, 10))
        self.nav_ind = tk.Canvas(self.side, width=5, height=26, bg=SIDE, highlightthickness=0, bd=0)
        self.nav_ind.ind = make_rr(5, 26, 2, ACC, SIDE); self.nav_ind.create_image(0, 0, anchor="nw", image=self.nav_ind.ind); self.nav_ind.place(x=4, y=74)
        self.nav_btns, self.pages = {}, {}
        for i, (k, ic, nm) in enumerate(zip(("con","dash","dsc","acc","bak","add","wld","cfg","fil"), ["▸","◈","◉","◈","▣","❖","◎","⚙","▤"], names)):
            b = tk.Label(self.side, text=f"  {ic}   {nm}", anchor="w", padx=14, pady=8, bg=SIDE, fg="#cbd5e1", font=("Sans", 9, "bold"), cursor="hand2")
            b.pack(fill=tk.X); b.bind("<Button-1>", lambda e, key=k, y=74+i*34: self.show_page(key, y))
            b.bind("<Enter>", lambda e, w=b, key=k: w.config(bg=CARD) if getattr(self, "cur_page", "") != key else None)
            b.bind("<Leave>", lambda e, w=b, key=k: w.config(bg=SIDE) if getattr(self, "cur_page", "") != key else None)
            self.nav_btns[k] = b
        main = tk.Frame(self.r, bg=BG); main.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        top = tk.Frame(main, bg=CARD, height=54, padx=14); top.pack(fill=tk.X); top.pack_propagate(False)
        self.st_lbl = tk.Label(top, text="● OFFLINE", fg="#f43f5e", bg=CARD, font=("Sans", 9, "bold")); self.st_lbl.pack(side=tk.LEFT)
        self.srv_var = tk.StringVar(value=self.inst)
        PillSelect(top, self.srv_var, list_instances(), self.switch_srv, w=104, bg=BG, parent_bg=CARD, border=BRD).pack(side=tk.LEFT, padx=6)
        PillSelect(top, self.theme_v, list(THEMES), lambda _: self.save_ui_pref(), w=136, bg=BG, parent_bg=CARD, border=BRD).pack(side=tk.LEFT, padx=4)
        PillSelect(top, self.lang_v, list(LANGS), lambda _: self.save_ui_pref(), w=68, bg=BG, parent_bg=CARD, border=BRD).pack(side=tk.LEFT, padx=4)
        self.stat_pill = tk.Label(top, text="0", fg="#94a3b8", bg=BG, padx=9, pady=4, font=("Monospace", 8, "bold")); self.stat_pill.pack(side=tk.LEFT, padx=6)
        for txt, fn, col, w in ((U[1], self.stop_srv, "#e11d48", 66), (U[0], self.core_start, "#16a34a", 72), ("Web", self.open_web, "#0284c7", 64)):
            PillButton(top, text=txt, command=fn, bg=col, w=w, parent_bg=CARD).pack(side=tk.RIGHT, padx=3, pady=12)
        self.body = tk.Frame(main, bg=BG, padx=14, pady=12); self.body.pack(fill=tk.BOTH, expand=True)
        def page(key):
            w, p = make_card(self.body, 885, 595, CARD, BG, BRD); self.pages[key] = w; return p
        def head(p, txt): tk.Label(p, text=txt, fg=ACC, bg=CARD, font=("Sans", 11, "bold")).pack(anchor="w", pady=(0, 12))
        def toggle_row(p, lbl, init, fn):
            rw = tk.Frame(p, bg=CARD); rw.pack(fill=tk.X, pady=7)
            tk.Label(rw, text=lbl, fg="#e2e8f0", bg=CARD, font=("Sans", 10)).pack(side=tk.LEFT)
            SlideSwitch(rw, initial=init, command=fn, on_col=ACC, bg_col=CARD).pack(side=tk.RIGHT)

        # 1 console
        p = page("con"); qb = tk.Frame(p, bg=CARD); qb.pack(fill=tk.X, pady=(0, 8))
        for t, fn in [(U[3], lambda: self.cmd("time set day")), (U[4], lambda: self.cmd("weather clear")), (U[5], self.quick_save), (U[6], lambda: self.cmd("list"))]:
            PillButton(qb, text=t, command=fn, bg="#1e293b", w=84, h=26, parent_bg=CARD).pack(side=tk.LEFT, padx=3)
        self.out = tk.Text(p, bg=BG, fg="#e2e8f0", font=("Monospace", 9), bd=0, padx=12, pady=10); self.out.pack(fill=tk.BOTH, expand=True)
        for _, line in self.core.logs_since(0)[0][-500:]: self.out.insert(tk.END, line + "\n")
        self.out.see(tk.END)
        cb2 = tk.Frame(p, bg=CARD, pady=8); cb2.pack(fill=tk.X)
        self.cmd_box = RoundedEntry(cb2, w=745, h=34, bg=BG, parent_bg=CARD, fg=ACC, border=BRD); self.cmd_box.pack(side=tk.LEFT)
        self.cmd_box.ent.bind("<Return>", lambda e: self.send_cmd()); PillButton(cb2, text=self.tr("Send ➤"), command=self.send_cmd, bg="#0284c7", w=92, h=34, parent_bg=CARD).pack(side=tk.RIGHT)

        # 2 automation
        p = page("dash"); head(p, U[7])
        toggle_row(p, self.tr("Auto-Crash Watchdog"), self.core.watchdog, self.tog_watchdog)
        toggle_row(p, self.tr("LAN Broadcast"), self.lan_on, self.tog_lan)
        toggle_row(p, self.tr("Discord Live Bridge"), self.dc["on"], self.tog_dc)
        toggle_row(p, self.tr("Allowlist Whitelist"), self.getp("allow-list").lower() == "true", self.tog_allow)
        toggle_row(p, self.tr("Xbox Live Auth (online-mode)"), self.getp("online-mode").lower() != "false", lambda v: self.setp("online-mode", str(v).lower()))
        toggle_row(p, self.tr("Xbox Friends Broadcast"), self.xbox.running, self.tog_xbox)
        try: mp = int(self.getp("max-players") or 10)
        except ValueError: mp = 10
        self.mp_lbl = tk.Label(p, text=f"{self.tr('Max Players')}: {mp}", fg="#cbd5e1", bg=CARD, font=("Sans", 9, "bold")); self.mp_lbl.pack(anchor="w", pady=(14, 2))
        SlideSlider(p, 2, 50, mp, on_change=lambda v: self.mp_lbl.config(text=f"{self.tr('Max Players')}: {v}"), on_done=lambda v: self.setp("max-players", str(v)), col=ACC, bg_col=CARD).pack(anchor="w")
        try: vd = int(self.getp("view-distance") or 16)
        except ValueError: vd = 16
        self.vd_lbl = tk.Label(p, text=f"{self.tr('View Distance')}: {vd}", fg="#cbd5e1", bg=CARD, font=("Sans", 9, "bold")); self.vd_lbl.pack(anchor="w", pady=(10, 2))
        SlideSlider(p, 6, 32, vd, on_change=lambda v: self.vd_lbl.config(text=f"{self.tr('View Distance')}: {v}"), on_done=lambda v: self.setp("view-distance", str(v)), col=ACC, bg_col=CARD).pack(anchor="w")
        self.sys_lbl = tk.Label(p, text="Host Telemetry: checking...", fg=ACC, bg=BG, padx=12, pady=6, font=("Monospace", 9, "bold"))
        self.sys_lbl.pack(anchor="w", pady=(14, 0))

        # 3 discord
        p = page("dsc"); head(p, U[8])
        for t, k, s in [("Webhook URL:", "hook", ""), ("Bot Token (2-way chat):", "tok", "*"), ("Channel ID:", "chan", ""), ("Admin Discord User IDs (comma-separated for !cmd):", "admins", "")]:
            tk.Label(p, text=t, fg="#cbd5e1", bg=CARD, font=("Sans", 9, "bold")).pack(anchor="w", pady=(6, 3))
            RoundedEntry(p, textvariable=self.dc_vars[k], show=s, w=835, h=36, bg=BG, parent_bg=CARD, fg=ACC, border=BRD).pack(anchor="w")
        PillButton(p, text=self.tr("Save & Send Test"), command=self.save_dc, bg="#16a34a", w=160, h=34, parent_bg=CARD).pack(anchor="w", pady=14)

        # 4 access
        p = page("acc"); head(p, U[9]); ga = tk.Frame(p, bg=CARD); ga.pack(fill=tk.X)
        acts = [(self.tr("Whitelist Player"), lambda: self.ask("Allowlist", "Gamertag:", 'allowlist add "{}"'), "#16a34a"), (self.tr("Op Player"), lambda: self.ask("Op", "Gamertag:", 'op "{}"'), "#0284c7"),
                (self.tr("Scan Coordinates"), lambda: self.cmd("querytarget @a"), "#4f46e5"), (self.tr("TP All to Coordinates"), self.tp_all, "#d97706")]
        for i, (t, c, bg) in enumerate(acts): PillButton(ga, text=t, command=c, bg=bg, w=195, h=36, parent_bg=CARD).grid(row=i//2, column=i%2, padx=8, pady=8, sticky="w")
        tk.Label(p, text=self.tr("XBOX & LAN DIRECT CONNECT"), fg=ACC, bg=CARD, font=("Sans", 11, "bold")).pack(anchor="w", pady=(14, 6))
        tk.Label(p, text="Best option: 'Xbox Friends Broadcast' (switch on the Sliders page) - your server shows up in the Xbox Friends tab.\n"
                 "1. Ensure UDP 19132 is open/forwarded on your host Device   2. Enter your host Device's local IP below.", fg="#cbd5e1", bg=CARD, justify="left", font=("Monospace", 9)).pack(anchor="w", pady=(0, 6))
        ip_row = tk.Frame(p, bg=CARD); ip_row.pack(anchor="w", pady=4)
        f1 = tk.Frame(ip_row, bg=CARD); f1.pack(side=tk.LEFT, padx=(0, 10))
        tk.Label(f1, text=self.tr("Device Local IP:"), fg="#94a3b8", bg=CARD, font=("Sans", 8, "bold")).pack(anchor="w")
        RoundedEntry(f1, textvariable=self.lan_ip_v, w=230, h=32, bg=BG, parent_bg=CARD, fg=ACC, border=BRD).pack(anchor="w")
        f2 = tk.Frame(ip_row, bg=CARD); f2.pack(side=tk.LEFT)
        tk.Label(f2, text=self.tr("Xbox Local IP (Direct LAN Unicast):"), fg="#94a3b8", bg=CARD, font=("Sans", 8, "bold")).pack(anchor="w")
        RoundedEntry(f2, textvariable=self.xbox_ip_v, w=230, h=32, bg=BG, parent_bg=CARD, fg=ACC, border=BRD).pack(anchor="w")
        brow = tk.Frame(p, bg=CARD); brow.pack(anchor="w", pady=4)
        for t, fn, col, w in ((self.tr("Copy LAN IP"), self.copy_lan, "#0d9488", 140), (self.tr("Copy DNS"), lambda: self.copy_txt("104.238.130.180"), "#4f46e5", 130),
                              (self.tr("Check UDP 19132"), self.check_udp, "#1e293b", 160), (self.tr("Get Xbox Broadcast"), self.get_xbox, "#0284c7", 170)):
            PillButton(brow, text=t, command=fn, bg=col, w=w, h=32, parent_bg=CARD).pack(side=tk.LEFT, padx=4)

        # 5 backups
        p = page("bak"); bh = tk.Frame(p, bg=CARD); bh.pack(fill=tk.X, pady=(0, 12))
        tk.Label(bh, text=U[10], fg=ACC, bg=CARD, font=("Sans", 11, "bold")).pack(side=tk.LEFT)
        PillButton(bh, text=U[11], command=self.make_bak, bg="#16a34a", w=140, h=32, parent_bg=CARD).pack(side=tk.RIGHT)
        PillButton(bh, text=self.tr("Update Engine"), command=self.run_upd_engine, bg="#4f46e5", w=135, h=32, parent_bg=CARD).pack(side=tk.RIGHT, padx=6)
        PillSelect(bh, self.abak_v, ["Off", "Every 1h", "Every 3h", "Every 6h", "Every 24h"], lambda v: update_pcfg(abak=v), w=108, h=32, bg=BG, parent_bg=CARD, border=BRD).pack(side=tk.RIGHT, padx=4)
        self.bak_wrap = tk.Frame(p, bg=CARD); self.bak_wrap.pack(fill=tk.BOTH, expand=True)

        # 6 mod hub
        p = page("add"); PillButton(p, text=self.tr("Import .mcaddon / .mcpack"), command=self.imp_addon, bg="#0284c7", w=210, h=34, parent_bg=CARD).pack(anchor="w", pady=(0, 12))
        mg = tk.Frame(p, bg=CARD); mg.pack(fill=tk.X)
        for i, (lbl, folder) in enumerate(MODS):
            src = find_mod(folder); done = bool(src and pack_installed(self.core.dir, src))
            PillButton(mg, text=(f"✓ {lbl} (reinstall)" if done else f"Install {lbl}"), command=lambda l=lbl, f=folder: self.install_mod(l, f), bg="#16a34a" if done else "#1e293b", w=260, h=36, parent_bg=CARD).grid(row=i//2, column=i%2, padx=8, pady=6, sticky="w")
        tk.Label(p, text="Packs are copied into the server and registered with the active world. Restart the server afterwards.", fg="#94a3b8", bg=CARD, font=("Sans", 9)).pack(anchor="w", pady=10)

        # 7 world
        p = page("wld"); head(p, U[12]); self.seed_v = tk.StringVar(value=self.getp("level-seed"))
        RoundedEntry(p, textvariable=self.seed_v, w=520, h=36, bg=BG, parent_bg=CARD, fg=ACC, border=BRD).pack(anchor="w", pady=4)
        PillButton(p, text=self.tr("Save World Seed"), command=self.save_seed, bg="#16a34a", w=160, h=34, parent_bg=CARD).pack(anchor="w", pady=(4, 14))
        gm = tk.Frame(p, bg=CARD); gm.pack(anchor="w", pady=4)
        for g in ("survival", "creative", "adventure"):
            PillButton(gm, text=f"Mode: {g.title()}", command=lambda g=g: [self.setp("gamemode", g), self.core.send(f"defaultgamemode {g}")], bg="#1e293b", w=145, h=32, parent_bg=CARD).pack(side=tk.LEFT, padx=4)
        wt = tk.Frame(p, bg=CARD); wt.pack(anchor="w", pady=(6, 4))
        tk.Label(wt, text=self.tr("World Type:"), fg="#cbd5e1", bg=CARD, font=("Sans", 9, "bold")).pack(side=tk.LEFT, padx=(0, 8))
        wt_v = tk.StringVar(value=self.getp("level-type") or "DEFAULT")
        PillSelect(wt, wt_v, ["DEFAULT", "FLAT", "LEGACY"], lambda v: self.setp("level-type", v), w=130, h=30, bg=BG, parent_bg=CARD, border=BRD).pack(side=tk.LEFT, padx=4)
        PillButton(wt, text=self.tr("Generate New World"), command=self.reset_world, bg="#e11d48", w=175, h=30, parent_bg=CARD).pack(side=tk.LEFT, padx=8)
        df = tk.Frame(p, bg=CARD); df.pack(anchor="w", pady=8)
        for d in ("peaceful", "easy", "normal", "hard"):
            PillButton(df, text=d.title(), command=lambda d=d: [self.setp("difficulty", d), self.core.send(f"difficulty {d}")], bg="#334155", w=110, h=32, parent_bg=CARD).pack(side=tk.LEFT, padx=4)

        # 8 config
        p = page("cfg"); hdr = tk.Frame(p, bg=CARD); hdr.pack(fill=tk.X, pady=(0, 8))
        tk.Label(hdr, text=U[13], fg=ACC, bg=CARD, font=("Sans", 11, "bold")).pack(side=tk.LEFT)
        PillButton(hdr, text=U[14], command=self.save_all_cfg, bg="#16a34a", w=155, h=30, parent_bg=CARD).pack(side=tk.RIGHT)
        g = tk.Frame(p, bg=CARD); g.pack(fill=tk.X); self.cfg_vars = {}
        for i, (k, lbl) in enumerate([("server-name","Server Name"),("server-port","IPv4 Port"),("server-portv6","IPv6 Port"),("tick-distance","Tick Distance (4-12)"),("max-threads","Server Threads"),("compression-threshold","Compression Bytes")]):
            f = tk.Frame(g, bg=CARD); f.grid(row=i//3, column=i%3, padx=6, pady=4, sticky="w")
            tk.Label(f, text=self.tr(lbl), fg="#94a3b8", bg=CARD, font=("Sans", 8, "bold")).pack(anchor="w", pady=(0, 2))
            v = tk.StringVar(value=self.getp(k)); self.cfg_vars[k] = v
            RoundedEntry(f, textvariable=v, w=265, h=32, bg=BG, parent_bg=CARD, fg=ACC, border=BRD).pack(anchor="w")
        dd = tk.Frame(p, bg=CARD); dd.pack(fill=tk.X, pady=(10, 6), padx=6)
        for idx, (k, lbl, opts, wd) in enumerate([("default-player-permission-level","Join Role:",["visitor","member","operator"],108),
                ("server-authoritative-movement","Movement:",["server-auth","server-auth-with-rewind","client-auth"],165), ("chat-restriction","Chat:",["None","Dropped","Disabled"],102)]):
            tk.Label(dd, text=self.tr(lbl), fg="#cbd5e1", bg=CARD, font=("Sans", 8, "bold")).pack(side=tk.LEFT, padx=(0 if idx == 0 else 10, 4))
            pv = tk.StringVar(value=self.getp(k) or opts[0])
            PillSelect(dd, pv, opts, lambda val, key=k: self.setp(key, val), w=wd, h=28, bg=BG, parent_bg=CARD, border=BRD).pack(side=tk.LEFT)
        sg = tk.Frame(p, bg=CARD); sg.pack(fill=tk.X, pady=(8, 0)); rules = load_pcfg().get("gamerules", {})
        toggles = [("prop","force-gamemode","Force Gamemode"),("prop","allow-cheats","Allow Cheats"),("rule","pvp","Player vs Player (PvP)"),("rule","keepinventory","Keep Inventory"),
                   ("rule","mobgriefing","Mob Griefing"),("rule","dofiretick","Fire Spread"),("rule","naturalregeneration","Natural Regen"),("rule","showcoordinates","Show Coordinates"),
                   ("rule","dodaylightcycle","Daylight Cycle"),("rule","doweathercycle","Weather Cycle"),("rule","domobspawning","Spawn Hostile Mobs"),("rule","commandblocksenabled","Enable Command Blocks")]
        for i, (kind, k, lbl) in enumerate(toggles):
            cell = tk.Frame(sg, bg=CARD, width=410, height=34); cell.grid(row=i//2, column=i%2, padx=8, pady=4, sticky="w"); cell.pack_propagate(False)
            tk.Label(cell, text=self.tr(lbl), fg="#e2e8f0", bg=CARD, font=("Sans", 9)).pack(side=tk.LEFT)
            init = rules.get(k, True) if kind == "rule" else self.getp(k).lower() == "true"
            SlideSwitch(cell, initial=init, command=(lambda v, key=k: self.set_rule(key, v)) if kind == "rule" else (lambda v, key=k: self.setp(key, str(v).lower())), on_col=ACC, bg_col=CARD).pack(side=tk.RIGHT)
        # 9 files (Pterodactyl-style file manager)
        p = page("fil"); fh = tk.Frame(p, bg=CARD); fh.pack(fill=tk.X, pady=(0, 8))
        tk.Label(fh, text=self.tr("SERVER FILE MANAGER"), fg=ACC, bg=CARD, font=("Sans", 11, "bold")).pack(side=tk.LEFT)
        PillButton(fh, text=self.tr("+ New File"), command=self.fm_new_file, bg="#16a34a", w=96, h=28, parent_bg=CARD).pack(side=tk.RIGHT, padx=3)
        PillButton(fh, text=self.tr("+ Folder"), command=self.fm_new_dir, bg="#0284c7", w=88, h=28, parent_bg=CARD).pack(side=tk.RIGHT, padx=3)
        PillButton(fh, text=self.tr("Upload"), command=self.fm_upload, bg="#4f46e5", w=82, h=28, parent_bg=CARD).pack(side=tk.RIGHT, padx=3)
        fb = tk.Frame(p, bg=CARD); fb.pack(fill=tk.X, pady=(0, 8))
        PillButton(fb, text=self.tr("Root"), command=lambda: self.fm_nav(""), bg="#1e293b", w=68, h=26, parent_bg=CARD).pack(side=tk.LEFT, padx=(0, 4))
        PillButton(fb, text=self.tr("Up"), command=self.fm_up, bg="#1e293b", w=58, h=26, parent_bg=CARD).pack(side=tk.LEFT, padx=(0, 8))
        self.fm_cwd = ""
        self.fm_path_lbl = tk.Label(fb, text="/", fg=ACC, bg=BG, padx=10, pady=4, font=("Monospace", 9, "bold"))
        self.fm_path_lbl.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.fm_wrap = tk.Frame(p, bg=CARD); self.fm_wrap.pack(fill=tk.BOTH, expand=True)
        self.show_page("con", 74); self.refresh_status()

    # -- navigation
    def show_page(self, key, ty):
        self.cur_page = key
        BG, SIDE, CARD, ACC, BRD = self.C
        for pg in self.pages.values(): pg.pack_forget()
        for k, b in self.nav_btns.items(): b.config(bg=CARD if k == key else SIDE, fg=ACC if k == key else "#cbd5e1")
        if key == "cfg":
            for k, v in self.cfg_vars.items(): v.set(self.getp(k))
        if key == "bak": self.ref_bak()
        if key == "fil": self.fm_nav(getattr(self, "fm_cwd", ""))
        pg = self.pages[key]; pg.pack(fill=tk.BOTH, expand=True, pady=(16, 0))
        self._slide_page(pg, 16); self._slide_nav(ty)
    def _slide_page(self, pg, pad):
        try:
            if pad <= 1: pg.pack_configure(pady=(0, 0)); return
            nxt = int(pad * 0.55); pg.pack_configure(pady=(nxt, 0))
            self.r.after(16, lambda: self._slide_page(pg, nxt))
        except tk.TclError: pass
    def _slide_nav(self, ty):
        try:
            cy = self.nav_ind.winfo_y()
            if abs(cy - ty) < 2: self.nav_ind.place(x=4, y=ty); return
            self.nav_ind.place(x=4, y=int(cy + (ty - cy) * 0.45)); self.r.after(14, lambda: self._slide_nav(ty))
        except tk.TclError: pass

    # -- actions
    def save_ui_pref(self): update_pcfg(theme=self.theme_v.get(), lang=self.lang_v.get()); self._build_ui()
    def switch_srv(self, name):
        if self.core.running:
            self.log("[Instance] Stop the server before switching instances"); self.srv_var.set(self.inst); return
        self.inst = name; update_pcfg(instance=name)
        self.core = ServerCore(resolve_dir(name), emit=lambda k, t="": self.q.put((k, t))); self.core.watchdog = load_pcfg().get("watchdog", True)
        self._build_ui(); self.log(f"[Instance] {name} ({self.core.dir})")
    def core_start(self):
        if not self.core.start() and not self.core.running: pass
    def stop_srv(self):
        if not self.core.stop(): self.log("[Info] Server isn't running")
    def send_cmd(self):
        c = self.cmd_box.ent.get().strip(); self.cmd_box.ent.delete(0, tk.END)
        if c: self.cmd(c)
    def ask(self, title, prompt, fmt):
        n = simpledialog.askstring(title, prompt)
        if n and n.strip(): self.cmd(fmt.format(n.strip().replace('"', "")))
    def tp_all(self):
        s = simpledialog.askstring("Teleport everyone", "Coordinates as: x y z")
        if not s: return
        try: x, y, z = (float(v) for v in s.replace(",", " ").split())
        except ValueError: self.log("[TP] enter three numbers, e.g. 0 80 0"); return
        self.cmd(f"tp @a {x:g} {y:g} {z:g}")
    def quick_save(self):
        if not self.core.running: self.log("[Info] Server isn't running"); return
        def go():
            p, msg = self.core.backup("quick"); self.q.put(("log", f"[Save] {msg}"))
            if p: self.core.prune("quick", 5)
        self.in_thread(go)
    def tog_watchdog(self, v): self.core.watchdog = v; update_pcfg(watchdog=v)
    def tog_lan(self, v): self.lan_on = v; self.lan_state = None; update_pcfg(lan_on=v); self.log(f"[LAN] broadcast {'ON' if v else 'OFF'}")
    def tog_dc(self, v): self.dc["on"] = v; update_pcfg(dc_on=v)
    def tog_allow(self, v): self.setp("allow-list", str(v).lower(), note=False); self.core.send("allowlist on" if v else "allowlist off")
    def tog_xbox(self, v): (self.xbox.start() if v else self.xbox.stop())
    def set_rule(self, k, v):
        r = load_pcfg().get("gamerules", {}); r[k] = bool(v); update_pcfg(gamerules=r)
        self.core.send(f"gamerule {k} {'true' if v else 'false'}"); self.log(f"[Rule] {k}={str(v).lower()}" + ("" if self.core.running else " (applied on next start)"))
    def save_dc(self):
        for k, v in self.dc_vars.items(): self.dc[k] = v.get().strip()
        update_pcfg(dc_hook=self.dc["hook"], dc_tok=self.dc["tok"], dc_chan=self.dc["chan"], dc_admins=self.dc["admins"], dc_on=self.dc["on"])
        self.discord.last_id = None; self.discord.notify(f"BedrockForge v{VERSION} connected!", force=True); self.log("[Discord] saved")
    def copy_txt(self, s): self.r.clipboard_clear(); self.r.clipboard_append(s); self.log(f"[Copied] {s}")
    def copy_lan(self):
        ip = self.lan_ip_v.get().strip(); update_pcfg(lan_ip=ip)
        if not ip:
            ip = local_ip()
            if behind_chromeos_nat(ip): self.log("[LAN] Type your host Device's local IP (Network Settings) - the container address is private"); return
        self.copy_txt(ip)
    def check_udp(self):
        pong = raknet_pong(int(self.getp("server-port") or 19132))
        update_pcfg(lan_ip=self.lan_ip_v.get().strip(), xbox_ip=self.xbox_ip_v.get().strip())
        self.log(f"[LAN Test] Pong OK: {pong_motd(pong)} -> targets: {all_bcast_targets(self.xbox_ip_v.get())}" if pong else "[Port] no answer - start the server first!")
    def get_xbox(self):
        self.log("[Xbox] downloading MCXboxBroadcast...")
        self.in_thread(lambda: self.q.put(("log", "[Xbox] " + self.xbox.download()[1])))
    def _lan_loop(self):
        if self.lan_on and self.core.running and self.core.ready:
            port = int(self.getp("server-port") or 19132)
            def go():
                ok, msg = lan_announce(port, self.xbox_ip_v.get().strip(), self.core.dir)
                if (ok, msg) != self.lan_state: self.lan_state = (ok, msg); self.q.put(("log", f"[LAN] {msg}"))
            self.in_thread(go)
        self.r.after(3000, self._lan_loop)
    def save_all_cfg(self):
        bad = []
        for k, v in self.cfg_vars.items():
            s = v.get().strip(); err = validate_prop(k, s)
            if err: bad.append(f"{k}: {err}")
            elif s != self.getp(k): set_prop(self.core.dir, k, s)
        if bad: messagebox.showerror("Not saved", "Fix these first:\n\n" + "\n".join(bad))
        else: messagebox.showinfo("Saved", "Settings saved" + (" - restart the server to apply." if self.core.running else "."))
    def reset_world(self):
        if self.core.running: self.log("[World] Stop the server before generating a new world"); return
        if not messagebox.askyesno("Generate New World", "Backup current world and generate a fresh world with your Seed & World Type?"): return
        self.core.backup("pre_reset")
        shutil.rmtree(os.path.join(self.core.dir, "worlds"), ignore_errors=True)
        self.log("[World] Old world backed up & cleared — click Start to generate the new world!")
    def save_seed(self):
        s = self.seed_v.get().strip()
        if self.setp("level-seed", s): self.log("[World] seed applies to NEW worlds only (rename/delete 'worlds' to generate one)")
    def run_upd_engine(self):
        if self.core.running: self.log("[Update] Stop the server before updating the Bedrock engine"); return
        if not messagebox.askyesno("Update Bedrock Engine", "Create a backup and download the latest Bedrock Dedicated Server?"): return
        self.log("[Update] Checking Mojang servers & downloading latest engine...")
        self.in_thread(lambda: self.q.put(("log", "[Update] " + self.core.update_engine()[1])))

    def _abak_loop(self):
        hrs = {"Every 1h": 1, "Every 3h": 3, "Every 6h": 6, "Every 24h": 24}.get(self.abak_v.get(), 0)
        if hrs and self.core.running and self.core.ready:
            def go():
                p, msg = self.core.backup("auto"); self.q.put(("log", f"[Auto-Backup] {msg}"))
                if p: self.core.prune("auto", 10)
            self.in_thread(go)
        self.r.after(max(1, hrs) * 3600 * 1000 if hrs else 60000, self._abak_loop)

    def make_bak(self):
        def go():
            p, msg = self.core.backup(); self.q.put(("log", f"[Backup] {msg}")); self.r.after(0, self.ref_bak)
        self.in_thread(go)
    def ref_bak(self):
        BG, SIDE, CARD, ACC, BRD = self.C
        for w in self.bak_wrap.winfo_children(): w.destroy()
        files = self.core.list_backups()[:8]
        if not files:
            tk.Label(self.bak_wrap, text=self.tr("No backups yet — click + Create Backup above."), fg="#64748b", bg=CARD, font=("Sans", 9)).pack(pady=30); return
        for fp in files:
            b = os.path.getsize(fp); sz = f"{b/1048576:.1f} MB" if b >= 1048576 else f"{max(1, b//1024)} KB"
            row = tk.Canvas(self.bak_wrap, width=835, height=48, bg=CARD, highlightthickness=0, bd=0); row.pack(pady=4)
            row.bg_img = make_rr(835, 48, 12, BG, CARD, BRD, 1); row.create_image(0, 0, anchor="nw", image=row.bg_img)
            row.create_text(16, 24, anchor="w", text=f"{os.path.basename(fp)}   ({sz})", fill="#e2e8f0", font=("Monospace", 9, "bold"))
            rb = PillButton(row, text=self.tr("Restore"), command=lambda x=fp: self.rest_bak(x), bg="#0284c7", w=82, h=28, parent_bg=BG)
            db = PillButton(row, text=self.tr("Delete"), command=lambda x=fp: self.del_bak(x), bg="#e11d48", w=74, h=28, parent_bg=BG)
            row.create_window(736, 24, anchor="e", window=rb); row.create_window(818, 24, anchor="e", window=db)
    def del_bak(self, fp):
        if messagebox.askyesno("Delete backup", f"Delete {os.path.basename(fp)}?"): self.core.delete_backup(fp); self.ref_bak()
    def rest_bak(self, fp):
        if not messagebox.askyesno("Restore World", f"Replace the current world with {os.path.basename(fp)}?\nThe current world is kept as worlds_pre_restore_*."): return
        ok, msg = self.core.restore_backup(fp); self.log(f"[Backup] {msg}")
    def imp_addon(self):
        fp = filedialog.askopenfilename(filetypes=[("Add-On", "*.mcaddon *.mcpack *.zip")])
        if not fp: return
        try:
            for m in import_addon_file(self.core.dir, fp): self.log(f"[Add-On] {m}")
        except (OSError, ValueError, zipfile.BadZipFile) as e: self.log(f"[Add-On] import failed: {e}")
    def install_mod(self, label, folder):
        src = find_mod(folder)
        if not src: self.log(f"[ModHub] {label}: files not found next to gui.py (addons/builtin_mods/{folder})"); return
        try: self.log(f"[ModHub] {install_pack(self.core.dir, src)}")
        except (OSError, ValueError, KeyError) as e: self.log(f"[ModHub] {label} failed: {e}")
        self._build_ui(); self.show_page("add", 74 + 5 * 34)
    def fm_nav(self, rel=""):
        BG, SIDE, CARD, ACC, BRD = self.C
        try:
            data = list_srv_files(self.core.dir, rel)
        except ValueError as e:
            self.log(f"[Files] {e}"); return
        self.fm_cwd = data["cwd"]
        self.fm_path_lbl.config(text="/" + self.fm_cwd)
        for w in self.fm_wrap.winfo_children(): w.destroy()
        entries = data["entries"][:12]
        if not entries:
            tk.Label(self.fm_wrap, text=self.tr("Empty directory."), fg="#64748b", bg=CARD, font=("Sans", 9)).pack(pady=30); return
        for ent in entries:
            sz = "DIR" if ent["is_dir"] else (f"{ent['size']/1048576:.1f} MB" if ent["size"] >= 1048576 else f"{max(1, ent['size']//1024)} KB")
            icon = "[DIR]" if ent["is_dir"] else "[FILE]"
            row = tk.Canvas(self.fm_wrap, width=835, height=36, bg=CARD, highlightthickness=0, bd=0); row.pack(pady=2)
            row.bg_img = make_rr(835, 36, 10, BG, CARD, BRD, 1); row.create_image(0, 0, anchor="nw", image=row.bg_img)
            row.create_text(14, 18, anchor="w", text=f"{icon}  {ent['name']}   ({sz})", fill="#e2e8f0", font=("Monospace", 9, "bold"))
            if ent["is_dir"]:
                ob = PillButton(row, text=self.tr("Open"), command=lambda r=ent["rel"]: self.fm_nav(r), bg="#0284c7", w=68, h=24, parent_bg=BG)
                row.create_window(676, 18, anchor="e", window=ob)
            else:
                eb = PillButton(row, text=self.tr("Edit"), command=lambda r=ent["rel"]: self.fm_edit(r), bg="#16a34a", w=68, h=24, parent_bg=BG)
                row.create_window(676, 18, anchor="e", window=eb)
            rb = PillButton(row, text=self.tr("Rename"), command=lambda r=ent["rel"], n=ent["name"]: self.fm_rename(r, n), bg="#334155", w=74, h=24, parent_bg=BG)
            db = PillButton(row, text=self.tr("Del"), command=lambda r=ent["rel"]: self.fm_delete(r), bg="#e11d48", w=54, h=24, parent_bg=BG)
            row.create_window(756, 18, anchor="e", window=rb); row.create_window(818, 18, anchor="e", window=db)

    def fm_up(self):
        if not getattr(self, "fm_cwd", ""): return
        self.fm_nav("/".join(self.fm_cwd.split("/")[:-1]))

    def fm_edit(self, rel):
        BG, SIDE, CARD, ACC, BRD = self.C
        try:
            fp = safe_srv_path(self.core.dir, rel)
            if os.path.getsize(fp) > 512 * 1024:
                messagebox.showwarning("Too Large", "Files larger than 512 KB cannot be opened in the inline editor."); return
            with open(fp, "r", encoding="utf-8", errors="replace") as f:
                content = f.read()
        except Exception as e:
            self.log(f"[Files] read error: {e}"); return
        win = tk.Toplevel(self.r); win.title(f"Edit: {rel}"); win.geometry("760x520"); win.configure(bg=BG)
        top = tk.Frame(win, bg=CARD, padx=12, pady=8); top.pack(fill=tk.X)
        tk.Label(top, text=f"/{rel}", fg=ACC, bg=CARD, font=("Monospace", 10, "bold")).pack(side=tk.LEFT)
        txt = tk.Text(win, bg=BG, fg="#e2e8f0", insertbackground=ACC, font=("Monospace", 10), bd=0, padx=12, pady=10)
        txt.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        txt.insert("1.0", content)
        def save():
            try:
                with open(fp, "w", encoding="utf-8") as f:
                    f.write(txt.get("1.0", "end-1c"))
                self.log(f"[Files] Saved /{rel}"); win.destroy(); self.fm_nav(self.fm_cwd)
            except Exception as e:
                messagebox.showerror("Save Failed", str(e))
        PillButton(top, text=self.tr("Save File"), command=save, bg="#16a34a", w=100, h=28, parent_bg=CARD).pack(side=tk.RIGHT)

    def fm_new_file(self):
        name = simpledialog.askstring("New File", "File name (e.g. rules.txt):", parent=self.r)
        if not name: return
        rel = f"{self.fm_cwd}/{name}".lstrip("/")
        try:
            fp = safe_srv_path(self.core.dir, rel)
            with open(fp, "w", encoding="utf-8") as f: f.write("")
            self.fm_nav(self.fm_cwd); self.fm_edit(rel)
        except Exception as e:
            messagebox.showerror("Error", str(e))

    def fm_new_dir(self):
        name = simpledialog.askstring("New Folder", "Folder name:", parent=self.r)
        if not name: return
        rel = f"{self.fm_cwd}/{name}".lstrip("/")
        try:
            os.makedirs(safe_srv_path(self.core.dir, rel), exist_ok=True)
            self.fm_nav(self.fm_cwd)
        except Exception as e:
            messagebox.showerror("Error", str(e))

    def fm_upload(self):
        src = filedialog.askopenfilename(title="Select file to upload into server folder")
        if not src: return
        rel = f"{self.fm_cwd}/{os.path.basename(src)}".lstrip("/")
        try:
            shutil.copy2(src, safe_srv_path(self.core.dir, rel))
            self.log(f"[Files] Uploaded /{rel}"); self.fm_nav(self.fm_cwd)
        except Exception as e:
            messagebox.showerror("Upload Failed", str(e))

    def fm_rename(self, rel, old_name):
        new_name = simpledialog.askstring("Rename", f"New name for {old_name}:", initialvalue=old_name, parent=self.r)
        if not new_name or new_name == old_name: return
        new_rel = f"{self.fm_cwd}/{new_name}".lstrip("/")
        try:
            os.rename(safe_srv_path(self.core.dir, rel), safe_srv_path(self.core.dir, new_rel))
            self.fm_nav(self.fm_cwd)
        except Exception as e:
            messagebox.showerror("Rename Failed", str(e))

    def fm_delete(self, rel):
        if not messagebox.askyesno("Delete", f"Delete /{rel}?"): return
        try:
            fp = safe_srv_path(self.core.dir, rel)
            if os.path.isdir(fp): shutil.rmtree(fp)
            elif os.path.isfile(fp): os.remove(fp)
            self.log(f"[Files] Deleted /{rel}"); self.fm_nav(self.fm_cwd)
        except Exception as e:
            messagebox.showerror("Delete Failed", str(e))

    def open_web(self):
        try:
            if not self.web:
                self.pin = ensure_web_pin()
                self.web = WebPanel(lambda: self.core, os.environ.get("BEDROCKFORGE_HOST", "127.0.0.1"), os.environ.get("BEDROCKFORGE_PORT", "8080"), self.pin, self.log); self.web.start()
            import webbrowser; webbrowser.open(self.web.url()); self.log(f"[Web] {self.web.url()}   PIN: {self.pin}")
        except (ValueError, OSError) as e: self.log(f"[Web] could not start: {e}"); self.web = None
    def on_close(self):
        if self.core.running:
            if not messagebox.askyesno("Quit", "The server is running. Stop it and exit?"): return
            self.core.stop()
            def wait():
                self.core.shutdown(25); self.r.after(0, self.finish_close)
            self.in_thread(wait); return
        self.finish_close()
    def finish_close(self):
        self.discord.close(); self.xbox.stop()
        if self.web: self.web.stop()
        self.r.destroy()

if __name__ == "__main__":
    if HEADLESS: run_headless()
    elif not HAVE_TK:
        sys.exit("Tkinter/Pillow not available. Install python3-tk and python3-pil, or run with --headless.")
    else:
        root = tk.Tk(className="BedrockForge"); BedrockForge(root); root.mainloop()
