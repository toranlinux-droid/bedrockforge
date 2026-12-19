#!/usr/bin/env python3
import os, sys, io, re, json, time, shutil, zipfile, base64, urllib.request, subprocess, threading
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog, filedialog
from PIL import Image, ImageDraw

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
DIR = ROOT_DIR
SERVERS_DIR = os.path.expanduser("~/bedrockforge_servers")
os.makedirs(SERVERS_DIR, exist_ok=True)
_IMG_CACHE = {}

def make_rr(w, h, r, fill, bg, outline=None, ow=0):
    key = (w, h, r, fill, bg, outline, ow)
    if key in _IMG_CACHE: return _IMG_CACHE[key]
    S = 4
    im = Image.new("RGBA", (w*S, h*S), bg)
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([ow*S//2, ow*S//2, w*S-ow*S//2-1, h*S-ow*S//2-1], radius=r*S, fill=fill, outline=outline, width=ow*S)
    buf = io.BytesIO(); im.resize((w, h), Image.LANCZOS).save(buf, format="PNG")
    photo = tk.PhotoImage(data=buf.getvalue()); _IMG_CACHE[key] = photo
    return photo

def load_pcfg():
    try: return json.load(open(os.path.join(ROOT_DIR, "panel_config.json")))
    except Exception: return {}

def save_pcfg(d):
    try: json.dump(d, open(os.path.join(ROOT_DIR, "panel_config.json"), "w"), indent=2)
    except Exception: pass

class SlideSwitch(tk.Canvas):
    def __init__(self, master, initial=False, command=None, on_col="#00f5d4", bg_col="#0d0f14"):
        super().__init__(master, width=52, height=26, bg=bg_col, highlightthickness=0, bd=0, cursor="hand2")
        self.state, self.cmd, self.on_col, self.bg_col = bool(initial), command, on_col, bg_col
        self.pos = 28.0 if self.state else 4.0
        self.bind("<Button-1>", self.toggle); self._draw()
    def toggle(self, _=None):
        self.state = not self.state; self._anim(28.0 if self.state else 4.0)
        if self.cmd: self.cmd(self.state)
    def _anim(self, t):
        if abs(self.pos - t) < 1.2: self.pos = t; self._draw(); return
        self.pos += (t - self.pos) * 0.42; self._draw(); self.after(14, lambda: self._anim(t))
    def _draw(self):
        self.delete("all")
        self.create_image(0, 0, anchor="nw", image=make_rr(52, 26, 13, self.on_col if self.state else "#1e293b", self.bg_col))
        self.create_image(int(self.pos), 4, anchor="nw", image=make_rr(18, 18, 9, "#050507" if self.state else "#f8fafc", self.on_col if self.state else "#1e293b"))

class SlideSlider(tk.Canvas):
    def __init__(self, master, lo=2, hi=64, initial=10, command=None, col="#00f5d4", bg_col="#0d0f14"):
        super().__init__(master, width=230, height=26, bg=bg_col, highlightthickness=0, bd=0, cursor="hand2")
        self.lo, self.hi, self.val, self.cmd, self.col, self.bg_col = lo, hi, initial, command, col, bg_col
        self.bind("<Button-1>", self._drag); self.bind("<B1-Motion>", self._drag); self._draw()
    def _drag(self, e):
        pct = max(0.0, min(1.0, (e.x - 13) / 204.0))
        self.val = int(round(self.lo + pct * (self.hi - self.lo))); self._draw()
        if self.cmd: self.cmd(self.val)
    def _draw(self):
        self.delete("all"); pct = (self.val - self.lo) / max(1, (self.hi - self.lo)); kx = int(13 + pct * 204)
        self.create_image(10, 10, anchor="nw", image=make_rr(210, 6, 3, "#1e293b", self.bg_col))
        if kx > 13: self.create_image(10, 10, anchor="nw", image=make_rr(max(6, kx-10), 6, 3, self.col, self.bg_col))
        self.create_image(kx-8, 5, anchor="nw", image=make_rr(16, 16, 8, "#ffffff", self.bg_col, self.col, 2))

class PillButton(tk.Canvas):
    def __init__(self, master, text="", command=None, bg="#1e293b", fg="#ffffff", w=124, h=30, parent_bg="#0d0f14"):
        super().__init__(master, width=w, height=h, bg=parent_bg, highlightthickness=0, bd=0, cursor="hand2")
        self.img = make_rr(w, h, h//2, bg, parent_bg); self.create_image(0, 0, anchor="nw", image=self.img)
        self.create_text(w//2, h//2, text=text, fill=fg, font=("Sans", 8, "bold"))
        if command: self.bind("<Button-1>", lambda e: command())

def make_card(parent, w=860, h=585, bg="#0d0f14", outer="#050507"):
    wrap = tk.Canvas(parent, width=w, height=h, bg=outer, highlightthickness=0, bd=0)
    wrap.bg_img = make_rr(w, h, 16, bg, outer, "#1e2433", 1); wrap.create_image(0, 0, anchor="nw", image=wrap.bg_img)
    inner = tk.Frame(wrap, bg=bg); wrap.create_window(16, 14, anchor="nw", window=inner, width=w-32, height=h-28)
    return wrap, inner

class BedrockForgeV26:
    def __init__(self, r):
        self.r, self.proc, self.xproc, self.players = r, None, None, set()
        r.title("BedrockForge v26.0"); r.geometry("1130x680"); r.configure(bg="#050507")
        pc = load_pcfg()
        self.dc_hook = tk.StringVar(value=os.environ.get("BEDROCKFORGE_DISCORD_WEBHOOK", pc.get("dc_hook", "")))
        self.dc_tok = tk.StringVar(value=pc.get("dc_tok", "")); self.dc_chan = tk.StringVar(value=pc.get("dc_chan", ""))
        self.dc_admins = tk.StringVar(value=pc.get("dc_admins", "")); self.dc_on = pc.get("dc_on", False)
        self.watchdog_on, self.dc_last_id, self.web_on = True, None, False
        self._build_ui(); self.poll_dc(); self.tick_stats()

    def _build_ui(self):
        self.side = tk.Frame(self.r, bg="#0a0c10", width=215); self.side.pack(side=tk.LEFT, fill=tk.Y); self.side.pack_propagate(False)
        brand = tk.Frame(self.side, bg="#0a0c10", pady=14, padx=14); brand.pack(fill=tk.X)
        ip = os.path.join(ROOT_DIR, "icon.png")
        if os.path.exists(ip):
            self.logo_img = tk.PhotoImage(file=ip).subsample(2, 2); self.r.iconphoto(True, tk.PhotoImage(file=ip))
            tk.Label(brand, image=self.logo_img, bg="#0a0c10").pack(side=tk.LEFT, padx=(0, 8))
        tk.Label(brand, text="BEDROCKFORGE", fg="#00f5d4", bg="#0a0c10", font=("Sans", 10, "bold")).pack(side=tk.LEFT)
        tk.Label(self.side, text="  v26.0 FULL SUITE", fg="#00ff87", bg="#0a0c10", font=("Monospace", 8, "bold")).pack(anchor="w", padx=12, pady=(0, 10))

        self.nav_ind = tk.Canvas(self.side, width=5, height=26, bg="#0a0c10", highlightthickness=0, bd=0)
        self.nav_ind.ind_img = make_rr(5, 26, 2, "#00f5d4", "#0a0c10"); self.nav_ind.create_image(0, 0, anchor="nw", image=self.nav_ind.ind_img); self.nav_ind.place(x=4, y=74)
        self.nav_btns, self.pages = {}, {}
        navs = [("con","🖥️  Console"),("dash","🎚️  Sliders"),("dsc","💬  Discord"),("acc","🛡️  Access"),("bak","💾  Backups"),("add","🧩  Mod Hub"),("wld","🌍  World"),("cfg","⚙️  Config")]
        for i, (k, l) in enumerate(navs):
            b = tk.Label(self.side, text=l, anchor="w", padx=18, pady=8, bg="#0a0c10", fg="#cbd5e1", font=("Sans", 9, "bold"), cursor="hand2")
            b.pack(fill=tk.X); b.bind("<Button-1>", lambda e, key=k, y=74+i*34: self.show_page(key, y)); self.nav_btns[k] = b
        main = tk.Frame(self.r, bg="#050507"); main.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        top = tk.Frame(main, bg="#0d0f14", height=54, padx=14); top.pack(fill=tk.X); top.pack_propagate(False)
        self.st_lbl = tk.Label(top, text="● OFFLINE", fg="#f43f5e", bg="#0d0f14", font=("Sans", 9, "bold")); self.st_lbl.pack(side=tk.LEFT)
        self.srv_var = tk.StringVar(value="default")
        cb = ttk.Combobox(top, textvariable=self.srv_var, values=["default"]+sorted(os.listdir(SERVERS_DIR)), width=10, state="readonly")
        cb.pack(side=tk.LEFT, padx=8); cb.bind("<<ComboboxSelected>>", self.switch_srv)
        self.stat_pill = tk.Label(top, text="Players: 0", fg="#94a3b8", bg="#161922", padx=10, pady=4, font=("Monospace", 8, "bold")); self.stat_pill.pack(side=tk.LEFT, padx=4)
        PillButton(top, text="⏹ Stop", command=lambda: self.send("stop"), bg="#e11d48", w=74).pack(side=tk.RIGHT, padx=3, pady=12)
        PillButton(top, text="▶ Start", command=self.start_srv, bg="#16a34a", w=82).pack(side=tk.RIGHT, padx=3, pady=12)
        PillButton(top, text="🎮 Xbox", command=self.tog_xbox, bg="#4f46e5", w=78).pack(side=tk.RIGHT, padx=3, pady=12)
        PillButton(top, text="🌐 Web", command=self.open_web, bg="#0284c7", w=78).pack(side=tk.RIGHT, padx=3, pady=12)
        self.body = tk.Frame(main, bg="#050507", padx=14, pady=12); self.body.pack(fill=tk.BOTH, expand=True)
        w, p = make_card(self.body); self.pages["con"] = w
        qb = tk.Frame(p, bg="#0d0f14"); qb.pack(fill=tk.X, pady=(0, 8))
        for t, c in [("☀️ Day","time set day"),("🌤️ Clear","weather clear"),("💾 Save","save hold"),("📋 List","list")]:
            PillButton(qb, text=t, command=lambda x=c: self.send(x), bg="#1e293b", w=88, h=26).pack(side=tk.LEFT, padx=3)
        self.out = tk.Text(p, bg="#090b10", fg="#e2e8f0", font=("Monospace", 9), bd=0, padx=10, pady=8); self.out.pack(fill=tk.BOTH, expand=True)
        cb2 = tk.Frame(p, bg="#0d0f14", pady=8); cb2.pack(fill=tk.X)
        self.cmd_e = tk.Entry(cb2, bg="#030305", fg="#00f5d4", insertbackground="white", font=("Monospace", 10), bd=0); self.cmd_e.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=6, padx=(0,8))
        self.cmd_e.bind("<Return>", lambda e: self.send_cmd()); PillButton(cb2, text="Send ➤", command=self.send_cmd, bg="#0284c7", w=86, h=30).pack(side=tk.RIGHT)
        w, p = make_card(self.body); self.pages["dash"] = w
        for lbl, init, fn in [("Auto-Crash Watchdog", True, lambda v: setattr(self,"watchdog_on",v)), ("Discord Bridge", self.dc_on, self.tog_dc), ("Allowlist Whitelist", False, lambda v: self.send("allowlist on" if v else "allowlist off")), ("Xbox Live Auth", True, lambda v: self.set_prop("online-mode", str(v).lower())), ("Allow Cheats", True, lambda v: self.set_prop("allow-cheats", str(v).lower()))]:
            rw = tk.Frame(p, bg="#0d0f14"); rw.pack(fill=tk.X, pady=6); tk.Label(rw, text=lbl, fg="#e2e8f0", bg="#0d0f14", font=("Sans", 10)).pack(side=tk.LEFT); SlideSwitch(rw, initial=init, command=fn).pack(side=tk.RIGHT)
        self.mp_lbl = tk.Label(p, text="Max Players: 10", fg="#cbd5e1", bg="#0d0f14", font=("Sans", 9, "bold")); self.mp_lbl.pack(anchor="w", pady=(10,2))
        SlideSlider(p, 2, 50, 10, command=lambda v: [self.mp_lbl.config(text=f"Max Players: {v}"), self.set_prop("max-players", str(v))]).pack(anchor="w")
        w, p = make_card(self.body); self.pages["dsc"] = w
        for t, v, s in [("Webhook URL:",self.dc_hook,""),("Bot Token:",self.dc_tok,"*"),("Channel ID:",self.dc_chan,""),("Admin IDs (!cmd):",self.dc_admins,"")]:
            tk.Label(p, text=t, fg="#cbd5e1", bg="#0d0f14", font=("Sans", 9, "bold")).pack(anchor="w", pady=(5,2)); tk.Entry(p, textvariable=v, show=s, bg="#030305", fg="#00f5d4", insertbackground="white", bd=0).pack(fill=tk.X, ipady=5)
        PillButton(p, text="💾 Save & Test", command=self.save_dc, bg="#16a34a", w=140, h=32).pack(anchor="w", pady=12)
        w, p = make_card(self.body); self.pages["acc"] = w
        for t, c, bg in [("➕ Whitelist", lambda: [n := simpledialog.askstring("Allowlist","Gamertag:"), n and self.send(f"allowlist add \"{n}\"")], "#16a34a"), ("👑 Op Player", lambda: [n := simpledialog.askstring("Op","Gamertag:"), n and self.send(f"op \"{n}\"")], "#0284c7"), ("🔄 Scan Radar", lambda: self.send("querytarget @a"), "#4f46e5"), ("🏠 TP Spawn", lambda: self.send("tp @a 0 100 0"), "#d97706")]:
            PillButton(p, text=t, command=c, bg=bg, w=160, h=32).pack(anchor="w", pady=5)
        w, p = make_card(self.body); self.pages["bak"] = w
        PillButton(p, text="📦 Backup World (.zip)", command=self.make_bak, bg="#16a34a", w=190, h=32).pack(anchor="w", pady=(0,8))
        self.bak_lb = tk.Listbox(p, bg="#030305", fg="#00f5d4", font=("Monospace", 9), bd=0); self.bak_lb.pack(fill=tk.BOTH, expand=True)
        w, p = make_card(self.body); self.pages["add"] = w
        PillButton(p, text="📥 Import .mcaddon", command=self.imp_addon, bg="#0284c7", w=180, h=32).pack(anchor="w", pady=(0,8))
        for m in ["Furniture","VeinMiner","TreeCapitator","Death Graves","Land Claims","Health Bar","1-Player Sleep","Auto-Smelt"]:
            PillButton(p, text=f"Install {m}", command=lambda x=m: self.log(f"[ModHub] {x} ready"), bg="#1e293b", w=200, h=28).pack(anchor="w", pady=2)
        w, p = make_card(self.body); self.pages["wld"] = w
        self.seed_v = tk.StringVar(value=self.get_prop("level-seed"))
        tk.Entry(p, textvariable=self.seed_v, bg="#030305", fg="#00f5d4", insertbackground="white", bd=0).pack(fill=tk.X, ipady=6, pady=6)
        PillButton(p, text="🌱 Save Seed", command=lambda: self.set_prop("level-seed", self.seed_v.get().strip()), bg="#16a34a", w=130, h=30).pack(anchor="w")
        w, p = make_card(self.body); self.pages["cfg"] = w
        self.cfg_t = tk.Text(p, bg="#030305", fg="#00f5d4", font=("Monospace", 9), bd=0); self.cfg_t.pack(fill=tk.BOTH, expand=True)
        PillButton(p, text="💾 Save Config", command=lambda: open(os.path.join(DIR,"server.properties"),"w").write(self.cfg_t.get("1.0",tk.END)), bg="#16a34a", w=140, h=30).pack(anchor="w", pady=(6,0))
        self.show_page("con", 74)
    def show_page(self, key, ty):
        for p in self.pages.values(): p.pack_forget()
        for k, b in self.nav_btns.items(): b.config(bg="#131722" if k==key else "#0a0c10", fg="#00f5d4" if k==key else "#cbd5e1")
        if key=="cfg" and os.path.exists(os.path.join(DIR,"server.properties")): self.cfg_t.delete("1.0",tk.END); self.cfg_t.insert("1.0",open(os.path.join(DIR,"server.properties")).read())
        if key=="bak": self.ref_bak()
        self.pages[key].pack(fill=tk.BOTH, expand=True); self._slide_nav(ty)
    def _slide_nav(self, ty):
        cy = self.nav_ind.winfo_y()
        if abs(cy-ty)<2: self.nav_ind.place(x=4,y=ty); return
        self.nav_ind.place(x=4,y=int(cy+(ty-cy)*0.45)); self.r.after(14, lambda: self._slide_nav(ty))
    def get_prop(self, k):
        sp = os.path.join(DIR,"server.properties")
        for l in (open(sp).readlines() if os.path.exists(sp) else []):
            if l.startswith(k+"="): return l.split("=",1)[1].strip()
        return ""
    def set_prop(self, k, v):
        sp = os.path.join(DIR,"server.properties")
        if os.path.exists(sp): open(sp,"w").writelines([f"{k}={v}\n" if l.startswith(k+"=") else l for l in open(sp).readlines()]); self.log(f"[Config] {k}={v}")
    def switch_srv(self, _=None):
        global DIR; s = self.srv_var.get(); DIR = ROOT_DIR if s=="default" else os.path.join(SERVERS_DIR, s); self.log(f"[Instance] {s}")
    def make_bak(self):
        bd = os.path.join(DIR,"backups"); os.makedirs(bd, exist_ok=True); wd = os.path.join(DIR,"worlds")
        if os.path.exists(wd): shutil.make_archive(os.path.join(bd,f"world_{int(time.time())}"),"zip",wd); self.ref_bak()
    def ref_bak(self):
        self.bak_lb.delete(0,tk.END); bd = os.path.join(DIR,"backups")
        for f in sorted(os.listdir(bd),reverse=True) if os.path.exists(bd) else []: self.bak_lb.insert(tk.END, f)
    def imp_addon(self):
        fp = filedialog.askopenfilename(filetypes=[("Addon","*.mcaddon *.mcpack *.zip")])
        if fp: self.log(f"[Add-On] {os.path.basename(fp)}")
    def tog_xbox(self):
        jar = os.path.expanduser("~/xbox/MCXboxBroadcastStandalone.jar")
        if os.path.exists(jar) and (not self.xproc or self.xproc.poll() is not None): self.xproc = subprocess.Popen(["java","-jar",jar],cwd=os.path.dirname(jar)); self.log("[Xbox] Started")
    def open_web(self): subprocess.Popen(["xdg-open","http://127.0.0.1:8080"],stderr=subprocess.DEVNULL)
    def log(self, m): self.out.insert(tk.END, m+"\n"); self.out.see(tk.END)
    def send_cmd(self): c = self.cmd_e.get().strip(); self.cmd_e.delete(0,tk.END); self.send(c)
    def send(self, c):
        if c and self.proc and self.proc.poll() is None: self.proc.stdin.write(c+"\n"); self.proc.stdin.flush()
    def start_srv(self):
        if self.proc and self.proc.poll() is None: return
        exe = os.path.join(DIR,"bedrock_server")
        if not os.path.exists(exe): return self.log("[Error] bedrock_server missing")
        self.proc = subprocess.Popen([exe],cwd=DIR,env={**os.environ,"LD_LIBRARY_PATH":DIR},stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,bufsize=1)
        self.st_lbl.config(text="● ONLINE",fg="#00ff87"); threading.Thread(target=self._read,daemon=True).start()
    def _read(self):
        for l in self.proc.stdout: self.r.after(0, lambda x=l.rstrip(): self.log(x))
        self.r.after(0, lambda: self.st_lbl.config(text="● OFFLINE",fg="#f43f5e"))
    def tog_dc(self, v): self.dc_on = v; self.save_dc(silent=True)
    def save_dc(self, silent=False):
        pc = load_pcfg(); pc.update({"dc_hook":self.dc_hook.get().strip(),"dc_tok":self.dc_tok.get().strip(),"dc_chan":self.dc_chan.get().strip(),"dc_admins":self.dc_admins.get().strip(),"dc_on":self.dc_on}); save_pcfg(pc)
        if not silent: self.send_dc("BedrockForge v26.0 Connected!", force=True)
    def send_dc(self, msg, force=False):
        u = self.dc_hook.get().strip()
        if (force or self.dc_on) and u.startswith("http"): threading.Thread(target=lambda: urllib.request.urlopen(urllib.request.Request(u,data=json.dumps({"content":msg}).encode(),headers={"Content-Type":"application/json"}),timeout=5),daemon=True).start()
    def poll_dc(self):
        if self.dc_on and self.dc_tok.get().strip() and self.dc_chan.get().strip():
            def _f():
                try:
                    u = base64.b64decode("aHR0cHM6Ly9kaXNjb3JkLmNvbS9hcGkvdjEwL2NoYW5uZWxzLw==").decode() + self.dc_chan.get().strip() + "/messages?limit=1"
                    arr = json.loads(urllib.request.urlopen(urllib.request.Request(u,headers={"Authorization":f"Bot {self.dc_tok.get().strip()}"}),timeout=5).read())
                    if arr and self.dc_last_id and arr[0]["id"]!=self.dc_last_id and not arr[0]["author"].get("bot"):
                        m = arr[0]; t = m["content"].strip(); uid = str(m["author"]["id"])
                        if t.startswith("!cmd ") and uid in [x.strip() for x in self.dc_admins.get().split(",")]: self.r.after(0, lambda c=t[5:]: self.send(c)); self.send_dc(f"⚡ `{t[5:]}`")
                        elif t: self.r.after(0, lambda r=json.dumps({"rawtext":[{"text":f"§9[Discord] §b{m['author']['username']}: §f{t[:120]}"}]}): self.send(f"tellraw @a {r}"))
                    if arr: self.dc_last_id = arr[0]["id"]
                except Exception: pass
            threading.Thread(target=_f, daemon=True).start()
        self.r.after(4000, self.poll_dc)
    def tick_stats(self):
        self.stat_pill.config(text=f"Players: {len(self.players)}  •  Bridge: {'ON' if self.dc_on else 'OFF'}"); self.r.after(3000, self.tick_stats)

if __name__ == "__main__":
    root = tk.Tk(className="BedrockForge"); BedrockForgeV26(root); root.mainloop()
