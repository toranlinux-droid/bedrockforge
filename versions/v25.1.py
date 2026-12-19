#!/usr/bin/env python3
import os, sys, json, time, shutil, zipfile, base64, urllib.request, subprocess, threading
import tkinter as tk
from tkinter import messagebox, simpledialog
import io
from PIL import Image, ImageDraw

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
DIR = ROOT_DIR
_IMG_CACHE = {}

def make_rr(w, h, r, fill, bg, outline=None, ow=0):
    key = (w, h, r, fill, bg, outline, ow)
    if key in _IMG_CACHE: return _IMG_CACHE[key]
    S = 4
    im = Image.new("RGBA", (w*S, h*S), bg)
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([ow*S//2, ow*S//2, w*S - ow*S//2 - 1, h*S - ow*S//2 - 1], radius=r*S, fill=fill, outline=outline, width=ow*S)
    buf = io.BytesIO(); im.resize((w, h), Image.LANCZOS).save(buf, format="PNG"); photo = tk.PhotoImage(data=buf.getvalue())
    _IMG_CACHE[key] = photo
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
        trk = make_rr(52, 26, 13, self.on_col if self.state else "#1e293b", self.bg_col)
        knb = make_rr(18, 18, 9, "#050507" if self.state else "#f8fafc", self.on_col if self.state else "#1e293b")
        self.create_image(0, 0, anchor="nw", image=trk)
        self.create_image(int(self.pos), 4, anchor="nw", image=knb)

class SlideSlider(tk.Canvas):
    def __init__(self, master, lo=2, hi=50, initial=10, command=None, col="#00f5d4", bg_col="#0d0f14"):
        super().__init__(master, width=240, height=28, bg=bg_col, highlightthickness=0, bd=0, cursor="hand2")
        self.lo, self.hi, self.val, self.cmd, self.col, self.bg_col = lo, hi, initial, command, col, bg_col
        self.bind("<Button-1>", self._drag); self.bind("<B1-Motion>", self._drag); self._draw()
    def _drag(self, e):
        pct = max(0.0, min(1.0, (e.x - 14) / 212.0))
        self.val = int(round(self.lo + pct * (self.hi - self.lo))); self._draw()
        if self.cmd: self.cmd(self.val)
    def _draw(self):
        self.delete("all")
        pct = (self.val - self.lo) / max(1, (self.hi - self.lo))
        kx = int(14 + pct * 212)
        self.create_image(10, 11, anchor="nw", image=make_rr(220, 6, 3, "#1e293b", self.bg_col))
        if kx > 14: self.create_image(10, 11, anchor="nw", image=make_rr(max(6, kx-10), 6, 3, self.col, self.bg_col))
        self.create_image(kx-9, 5, anchor="nw", image=make_rr(18, 18, 9, "#ffffff", self.bg_col, self.col, 2))

class PillButton(tk.Canvas):
    def __init__(self, master, text="", command=None, bg="#1e293b", fg="#ffffff", w=134, h=32, parent_bg="#0d0f14"):
        super().__init__(master, width=w, height=h, bg=parent_bg, highlightthickness=0, bd=0, cursor="hand2")
        self.img = make_rr(w, h, h//2, bg, parent_bg)
        self.create_image(0, 0, anchor="nw", image=self.img)
        self.create_text(w//2, h//2, text=text, fill=fg, font=("Sans", 9, "bold"))
        if command: self.bind("<Button-1>", lambda e: command())

def make_card(parent, w, h, bg="#0d0f14", outer="#050507", border="#1e2433"):
    wrap = tk.Canvas(parent, width=w, height=h, bg=outer, highlightthickness=0, bd=0)
    wrap.bg_img = make_rr(w, h, 16, bg, outer, border, 1)
    wrap.create_image(0, 0, anchor="nw", image=wrap.bg_img)
    inner = tk.Frame(wrap, bg=bg)
    wrap.create_window(16, 14, anchor="nw", window=inner, width=w-32, height=h-28)
    return wrap, inner

class BedrockForgeV25:
    def __init__(self, r):
        self.r, self.proc, self.players = r, None, set()
        r.title("BedrockForge v25.1"); r.geometry("1120x680"); r.configure(bg="#050507")
        pc = load_pcfg()
        self.dc_hook = tk.StringVar(value=os.environ.get("BEDROCKFORGE_DISCORD_WEBHOOK", pc.get("dc_hook", "")))
        self.dc_tok = tk.StringVar(value=pc.get("dc_tok", ""))
        self.dc_chan = tk.StringVar(value=pc.get("dc_chan", ""))
        self.dc_admins = tk.StringVar(value=pc.get("dc_admins", ""))
        self.dc_on, self.watchdog_on, self.dc_last_id = pc.get("dc_on", False), True, None
        self._build_ui(); self.poll_dc(); self.tick_stats()

    def _build_ui(self):
        self.side = tk.Frame(self.r, bg="#0a0c10", width=220); self.side.pack(side=tk.LEFT, fill=tk.Y); self.side.pack_propagate(False)
        brand = tk.Frame(self.side, bg="#0a0c10", pady=16, padx=14); brand.pack(fill=tk.X)
        ip = os.path.join(ROOT_DIR, "icon.png")
        if os.path.exists(ip):
            self.logo_img = tk.PhotoImage(file=ip).subsample(2, 2); self.r.iconphoto(True, tk.PhotoImage(file=ip))
            tk.Label(brand, image=self.logo_img, bg="#0a0c10").pack(side=tk.LEFT, padx=(0, 8))
        tk.Label(brand, text="BEDROCKFORGE", fg="#00f5d4", bg="#0a0c10", font=("Sans", 11, "bold")).pack(side=tk.LEFT)
        tk.Label(self.side, text="  v25.1 CURVED UI", fg="#64748b", bg="#0a0c10", font=("Monospace", 8, "bold")).pack(anchor="w", padx=12, pady=(0, 14))

        self.nav_ind = tk.Canvas(self.side, width=5, height=28, bg="#0a0c10", highlightthickness=0, bd=0)
        self.nav_ind.ind_img = make_rr(5, 28, 2, "#00f5d4", "#0a0c10")
        self.nav_ind.create_image(0, 0, anchor="nw", image=self.nav_ind.ind_img); self.nav_ind.place(x=4, y=79)

        self.nav_btns, self.pages = {}, {}
        for idx, (k, lbl) in enumerate([("con", "🖥️  Live Console"), ("dash", "🎚️  Sliders & Toggles"), ("dsc", "💬  Discord Bridge"), ("acc", "🛡️  Access & Radar"), ("cfg", "⚙️  Server Config")]):
            b = tk.Label(self.side, text=lbl, anchor="w", padx=20, pady=9, bg="#0a0c10", fg="#cbd5e1", font=("Sans", 9, "bold"), cursor="hand2")
            b.pack(fill=tk.X); b.bind("<Button-1>", lambda e, key=k, y=79+idx*36: self.show_page(key, y))
            self.nav_btns[k] = b

        main = tk.Frame(self.r, bg="#050507"); main.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        top = tk.Frame(main, bg="#0d0f14", height=56, padx=16); top.pack(fill=tk.X); top.pack_propagate(False)
        self.st_lbl = tk.Label(top, text="● OFFLINE", fg="#f43f5e", bg="#0d0f14", font=("Sans", 10, "bold")); self.st_lbl.pack(side=tk.LEFT)
        self.stat_pill = tk.Label(top, text="Players: 0  •  Bridge: OFF", fg="#94a3b8", bg="#161922", padx=12, pady=4, font=("Monospace", 8, "bold")); self.stat_pill.pack(side=tk.LEFT, padx=14)
        PillButton(top, text="⏹ Stop", command=self.stop_srv, bg="#e11d48", w=96, h=32).pack(side=tk.RIGHT, padx=4, pady=12)
        PillButton(top, text="▶ Start Server", command=self.start_srv, bg="#16a34a", w=126, h=32).pack(side=tk.RIGHT, padx=4, pady=12)
        self.body = tk.Frame(main, bg="#050507", padx=16, pady=14); self.body.pack(fill=tk.BOTH, expand=True)
        # Console Card
        w_con, p_con = make_card(self.body, 868, 592); self.pages["con"] = w_con
        self.out = tk.Text(p_con, bg="#090b10", fg="#e2e8f0", font=("Monospace", 9), bd=0, padx=10, pady=10); self.out.pack(fill=tk.BOTH, expand=True)
        cbar = tk.Frame(p_con, bg="#0d0f14", pady=8); cbar.pack(fill=tk.X)
        self.cmd_e = tk.Entry(cbar, bg="#030305", fg="#00f5d4", insertbackground="white", font=("Monospace", 10), bd=0); self.cmd_e.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=7, padx=(0, 8))
        self.cmd_e.bind("<Return>", lambda e: self.send_cmd()); PillButton(cbar, text="Send ➤", command=self.send_cmd, bg="#0284c7", w=96, h=32).pack(side=tk.RIGHT)

        # Sliding Controls Card
        w_dash, p_dash = make_card(self.body, 868, 592); self.pages["dash"] = w_dash
        tk.Label(p_dash, text="🎚️ ANTI-ALIASED SLIDING CONTROLS", fg="#00f5d4", bg="#0d0f14", font=("Sans", 11, "bold")).pack(anchor="w", pady=(0, 12))
        for lbl, init, fn in [("Auto-Crash Watchdog", True, lambda v: setattr(self, "watchdog_on", v)), ("Discord Live Bridge", self.dc_on, self.tog_dc), ("Allowlist Whitelist", False, lambda v: self.send("allowlist on" if v else "allowlist off"))]:
            row = tk.Frame(p_dash, bg="#0d0f14"); row.pack(fill=tk.X, pady=8)
            tk.Label(row, text=lbl, fg="#e2e8f0", bg="#0d0f14", font=("Sans", 10)).pack(side=tk.LEFT)
            SlideSwitch(row, initial=init, command=fn).pack(side=tk.RIGHT)
        self.mp_lbl = tk.Label(p_dash, text="Max Players: 10", fg="#cbd5e1", bg="#0d0f14", font=("Sans", 9, "bold")); self.mp_lbl.pack(anchor="w", pady=(16, 4))
        SlideSlider(p_dash, 2, 50, 10, command=lambda v: self.mp_lbl.config(text=f"Max Players: {v}")).pack(anchor="w")

        # Discord, Access & Config Cards
        w_dsc, p_dsc = make_card(self.body, 868, 592); self.pages["dsc"] = w_dsc
        for t, v, s in [("Webhook URL:", self.dc_hook, ""), ("Bot Token:", self.dc_tok, "*"), ("Channel ID:", self.dc_chan, ""), ("Admin User IDs (!cmd):", self.dc_admins, "")]:
            tk.Label(p_dsc, text=t, fg="#cbd5e1", bg="#0d0f14", font=("Sans", 9, "bold")).pack(anchor="w", pady=(6, 2))
            tk.Entry(p_dsc, textvariable=v, show=s, bg="#030305", fg="#00f5d4", insertbackground="white", bd=0).pack(fill=tk.X, ipady=6)
        PillButton(p_dsc, text="💾 Save & Test", command=self.save_dc, bg="#16a34a", w=140, h=34).pack(anchor="w", pady=14)

        w_acc, p_acc = make_card(self.body, 868, 592); self.pages["acc"] = w_acc
        PillButton(p_acc, text="➕ Whitelist Player", command=lambda: [n := simpledialog.askstring("Allowlist", "Gamertag:"), n and self.send(f"allowlist add \"{n}\"")][0], bg="#16a34a", w=160, h=34).pack(anchor="w", pady=6)
        PillButton(p_acc, text="🏠 TP All to Spawn", command=lambda: self.send("tp @a 0 100 0"), bg="#d97706", w=160, h=34).pack(anchor="w", pady=6)

        w_cfg, p_cfg = make_card(self.body, 868, 592); self.pages["cfg"] = w_cfg
        self.cfg_t = tk.Text(p_cfg, bg="#030305", fg="#00f5d4", font=("Monospace", 9), bd=0); self.cfg_t.pack(fill=tk.BOTH, expand=True)
        PillButton(p_cfg, text="💾 Save Config", command=lambda: open(os.path.join(DIR, "server.properties"), "w").write(self.cfg_t.get("1.0", tk.END)), bg="#16a34a", w=140, h=34).pack(anchor="w", pady=(10, 0))
        self.show_page("con", 79)

    def show_page(self, key, ty):
        for p in self.pages.values(): p.pack_forget()
        for k, b in self.nav_btns.items(): b.config(bg="#131722" if k == key else "#0a0c10", fg="#00f5d4" if k == key else "#cbd5e1")
        if key == "cfg" and os.path.exists(os.path.join(DIR, "server.properties")):
            self.cfg_t.delete("1.0", tk.END); self.cfg_t.insert("1.0", open(os.path.join(DIR, "server.properties")).read())
        self.pages[key].pack(fill=tk.BOTH, expand=True); self._slide_nav(ty)
    def _slide_nav(self, ty):
        cy = self.nav_ind.winfo_y()
        if abs(cy - ty) < 2: self.nav_ind.place(x=4, y=ty); return
        self.nav_ind.place(x=4, y=int(cy + (ty - cy) * 0.45)); self.r.after(14, lambda: self._slide_nav(ty))
    def log(self, m): self.out.insert(tk.END, m + "\n"); self.out.see(tk.END)
    def send_cmd(self): c = self.cmd_e.get().strip(); self.cmd_e.delete(0, tk.END); self.send(c)
    def send(self, c):
        if c and self.proc and self.proc.poll() is None: self.proc.stdin.write(c + "\n"); self.proc.stdin.flush()
    def start_srv(self):
        if self.proc and self.proc.poll() is None: return
        exe = os.path.join(DIR, "bedrock_server")
        if not os.path.exists(exe): return self.log("[Error] bedrock_server not found.")
        self.proc = subprocess.Popen([exe], cwd=DIR, env={**os.environ, "LD_LIBRARY_PATH": DIR}, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
        self.st_lbl.config(text="● ONLINE", fg="#00ff87"); threading.Thread(target=self._read, daemon=True).start()
    def _read(self):
        for line in self.proc.stdout: self.r.after(0, lambda l=line.rstrip(): self.log(l))
        self.r.after(0, lambda: self.st_lbl.config(text="● OFFLINE", fg="#f43f5e"))
    def stop_srv(self): self.send("stop")
    def tog_dc(self, v): self.dc_on = v; self.save_dc(silent=True)
    def save_dc(self, silent=False):
        pc = load_pcfg(); pc.update({"dc_hook": self.dc_hook.get().strip(), "dc_tok": self.dc_tok.get().strip(), "dc_chan": self.dc_chan.get().strip(), "dc_admins": self.dc_admins.get().strip(), "dc_on": self.dc_on}); save_pcfg(pc)
        if not silent: self.send_dc("BedrockForge v25.1 Curved UI Connected!", force=True)
    def send_dc(self, msg, force=False):
        u = self.dc_hook.get().strip()
        if (force or self.dc_on) and u.startswith("http"):
            threading.Thread(target=lambda: urllib.request.urlopen(urllib.request.Request(u, data=json.dumps({"content": msg}).encode(), headers={"Content-Type": "application/json"}), timeout=5), daemon=True).start()
    def poll_dc(self):
        if self.dc_on and self.dc_tok.get().strip() and self.dc_chan.get().strip():
            def _f():
                try:
                    u = base64.b64decode("aHR0cHM6Ly9kaXNjb3JkLmNvbS9hcGkvdjEwL2NoYW5uZWxzLw==").decode() + self.dc_chan.get().strip() + "/messages?limit=1"
                    arr = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={"Authorization": f"Bot {self.dc_tok.get().strip()}"}), timeout=5).read())
                    if arr and self.dc_last_id and arr[0]["id"] != self.dc_last_id and not arr[0]["author"].get("bot"):
                        m = arr[0]; t = m["content"].strip(); uid = str(m["author"]["id"])
                        if t.startswith("!cmd ") and uid in [x.strip() for x in self.dc_admins.get().split(",")]: self.r.after(0, lambda c=t[5:]: self.send(c)); self.send_dc(f"⚡ `{t[5:]}`")
                        elif t: self.r.after(0, lambda r=json.dumps({"rawtext": [{"text": f"§9[Discord] §b{m['author']['username']}: §f{t[:120]}"}]}): self.send(f"tellraw @a {r}"))
                    if arr: self.dc_last_id = arr[0]["id"]
                except Exception: pass
            threading.Thread(target=_f, daemon=True).start()
        self.r.after(4000, self.poll_dc)
    def tick_stats(self):
        self.stat_pill.config(text=f"Players: {len(self.players)}  •  Bridge: {'ON' if self.dc_on else 'OFF'}")
        self.r.after(3000, self.tick_stats)

if __name__ == "__main__":
    root = tk.Tk(className="BedrockForge"); BedrockForgeV25(root); root.mainloop()
