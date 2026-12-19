#!/usr/bin/env python3
import os, sys, json, time, shutil, zipfile, base64, urllib.request, subprocess, threading
import tkinter as tk
from tkinter import messagebox, simpledialog

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
DIR = ROOT_DIR
SERVERS_DIR = os.path.expanduser("~/bedrockforge_servers")
os.makedirs(SERVERS_DIR, exist_ok=True)

def load_pcfg():
    try: return json.load(open(os.path.join(ROOT_DIR, "panel_config.json")))
    except Exception: return {}

def save_pcfg(d):
    try: json.dump(d, open(os.path.join(ROOT_DIR, "panel_config.json"), "w"), indent=2)
    except Exception: pass

class SlideSwitch(tk.Canvas):
    def __init__(self, master, initial=False, command=None, on_col="#00f5d4", bg_col="#0d0f14"):
        super().__init__(master, width=48, height=24, bg=bg_col, highlightthickness=0, cursor="hand2")
        self.state, self.cmd, self.on_col = bool(initial), command, on_col
        self.pos = 26.0 if self.state else 4.0
        self.bind("<Button-1>", self.toggle)
        self._draw()
    def toggle(self, _=None):
        self.state = not self.state
        self._anim(26.0 if self.state else 4.0)
        if self.cmd: self.cmd(self.state)
    def set_state(self, val):
        self.state = bool(val); self._anim(26.0 if self.state else 4.0)
    def _anim(self, target):
        if abs(self.pos - target) < 1.5: self.pos = target; self._draw(); return
        self.pos += (target - self.pos) * 0.42; self._draw()
        self.after(14, lambda: self._anim(target))
    def _draw(self):
        self.delete("all")
        track = self.on_col if self.state else "#1e293b"
        self.create_oval(2, 2, 22, 22, fill=track, outline="")
        self.create_oval(26, 2, 46, 22, fill=track, outline="")
        self.create_rectangle(12, 2, 36, 22, fill=track, outline="")
        x = int(self.pos)
        self.create_oval(x, 4, x+16, 20, fill="#050507" if self.state else "#cbd5e1", outline="")

class SlideSlider(tk.Canvas):
    def __init__(self, master, from_=1, to=64, initial=10, command=None, col="#00f5d4", bg_col="#0d0f14"):
        super().__init__(master, width=220, height=26, bg=bg_col, highlightthickness=0, cursor="hand2")
        self.lo, self.hi, self.val, self.cmd, self.col = from_, to, initial, command, col
        self.bind("<Button-1>", self._drag); self.bind("<B1-Motion>", self._drag)
        self._draw()
    def _drag(self, e):
        pct = max(0.0, min(1.0, (e.x - 12) / 196.0))
        self.val = int(round(self.lo + pct * (self.hi - self.lo)))
        self._draw()
        if self.cmd: self.cmd(self.val)
    def _draw(self):
        self.delete("all")
        pct = (self.val - self.lo) / max(1, (self.hi - self.lo))
        kx = int(12 + pct * 196)
        self.create_rectangle(12, 11, 208, 15, fill="#1e293b", outline="")
        self.create_rectangle(12, 11, kx, 15, fill=self.col, outline="")
        self.create_oval(kx-7, 6, kx+7, 20, fill="#ffffff", outline=self.col, width=2)

class PillButton(tk.Label):
    def __init__(self, master, text="", command=None, bg="#1e293b", fg="#ffffff", padx=12, pady=6):
        super().__init__(master, text=text, bg=bg, fg=fg, padx=padx, pady=pady, font=("Sans", 9, "bold"), cursor="hand2")
        if command: self.bind("<Button-1>", lambda e: command())
    def set_bg(self, c): self.config(bg=c)
    def set_text(self, t): self.config(text=t)

class BedrockForgeV25:
    def __init__(self, r):
        self.r, self.proc, self.players = r, None, set()
        r.title("BedrockForge v25.0"); r.geometry("1120x680"); r.configure(bg="#050507")
        pc = load_pcfg()
        self.dc_hook = tk.StringVar(value=os.environ.get("BEDROCKFORGE_DISCORD_WEBHOOK", pc.get("dc_hook", "")))
        self.dc_tok = tk.StringVar(value=pc.get("dc_tok", ""))
        self.dc_chan = tk.StringVar(value=pc.get("dc_chan", ""))
        self.dc_admins = tk.StringVar(value=pc.get("dc_admins", ""))
        self.dc_on, self.watchdog_on, self.dc_last_id = pc.get("dc_on", False), True, None
        self._build_ui(); self.poll_dc(); self.tick_stats()
    def _build_ui(self):
        self.side = tk.Frame(self.r, bg="#0a0c10", width=215); self.side.pack(side=tk.LEFT, fill=tk.Y); self.side.pack_propagate(False)
        brand = tk.Frame(self.side, bg="#0a0c10", pady=16, padx=14); brand.pack(fill=tk.X)
        ip = os.path.join(ROOT_DIR, "icon.png")
        if os.path.exists(ip):
            self.logo_img = tk.PhotoImage(file=ip).subsample(2, 2); self.r.iconphoto(True, tk.PhotoImage(file=ip))
            tk.Label(brand, image=self.logo_img, bg="#0a0c10").pack(side=tk.LEFT, padx=(0, 8))
        tk.Label(brand, text="BEDROCKFORGE", fg="#00f5d4", bg="#0a0c10", font=("Sans", 11, "bold")).pack(side=tk.LEFT)
        tk.Label(self.side, text="  v25.0 REDIGN", fg="#64748b", bg="#0a0c10", font=("Monospace", 8, "bold")).pack(anchor="w", padx=12, pady=(0, 14))

        self.nav_ind = tk.Frame(self.side, bg="#00f5d4", width=4, height=34); self.nav_ind.place(x=0, y=76)
        self.nav_btns, self.pages = {}, {}
        for idx, (k, lbl) in enumerate([("con", "🖥️  Live Console"), ("dash", "📊  Controls & Sliders"), ("dsc", "💬  Discord Bridge"), ("acc", "🛡️  Access & Radar"), ("cfg", "⚙️  Server Config")]):
            b = tk.Label(self.side, text=lbl, anchor="w", padx=18, pady=9, bg="#0a0c10", fg="#cbd5e1", font=("Sans", 9, "bold"), cursor="hand2")
            b.pack(fill=tk.X); b.bind("<Button-1>", lambda e, key=k, y=76+idx*36: self.show_page(key, y))
            self.nav_btns[k] = b

        main = tk.Frame(self.r, bg="#050507"); main.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        top = tk.Frame(main, bg="#0d0f14", height=54, padx=16); top.pack(fill=tk.X); top.pack_propagate(False)
        self.st_lbl = tk.Label(top, text="● OFFLINE", fg="#f43f5e", bg="#0d0f14", font=("Sans", 10, "bold")); self.st_lbl.pack(side=tk.LEFT)
        self.stat_pill = tk.Label(top, text="CPU 0%  •  RAM 0 MB  •  0 Players", fg="#94a3b8", bg="#161922", padx=10, pady=4, font=("Monospace", 8, "bold")); self.stat_pill.pack(side=tk.LEFT, padx=14)
        PillButton(top, text="⏹ Stop", command=self.stop_srv, bg="#e11d48").pack(side=tk.RIGHT, padx=4, pady=11)
        PillButton(top, text="▶ Start Server", command=self.start_srv, bg="#16a34a").pack(side=tk.RIGHT, padx=4, pady=11)
        self.body = tk.Frame(main, bg="#050507", padx=16, pady=14); self.body.pack(fill=tk.BOTH, expand=True)
        # Console Page
        p_con = tk.Frame(self.body, bg="#050507"); self.pages["con"] = p_con
        self.out = tk.Text(p_con, bg="#090b10", fg="#e2e8f0", font=("Monospace", 9), bd=0, padx=10, pady=10); self.out.pack(fill=tk.BOTH, expand=True)
        cbar = tk.Frame(p_con, bg="#0d0f14", pady=6, padx=8); cbar.pack(fill=tk.X, pady=(8, 0))
        self.cmd_e = tk.Entry(cbar, bg="#030305", fg="#00f5d4", insertbackground="white", font=("Monospace", 10), bd=0); self.cmd_e.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=6, padx=(0, 8))
        self.cmd_e.bind("<Return>", lambda e: self.send_cmd()); PillButton(cbar, text="Send ➤", command=self.send_cmd, bg="#0284c7").pack(side=tk.RIGHT)

        # Sliding Controls Page
        p_dash = tk.Frame(self.body, bg="#0d0f14", padx=20, pady=18); self.pages["dash"] = p_dash
        tk.Label(p_dash, text="🎚️ SLIDING SERVER & BRIDGE CONTROLS", fg="#00f5d4", bg="#0d0f14", font=("Sans", 11, "bold")).pack(anchor="w", pady=(0, 12))
        for lbl, init, fn in [("Auto-Crash Watchdog", True, lambda v: setattr(self, "watchdog_on", v)), ("Discord Live Bridge", self.dc_on, self.tog_dc), ("Allowlist Whitelist", False, lambda v: self.send("allowlist on" if v else "allowlist off"))]:
            row = tk.Frame(p_dash, bg="#0d0f14"); row.pack(fill=tk.X, pady=7)
            tk.Label(row, text=lbl, fg="#e2e8f0", bg="#0d0f14", font=("Sans", 10)).pack(side=tk.LEFT)
            SlideSwitch(row, initial=init, command=fn).pack(side=tk.RIGHT)
        self.mp_lbl = tk.Label(p_dash, text="Max Players: 10", fg="#cbd5e1", bg="#0d0f14", font=("Sans", 9, "bold")); self.mp_lbl.pack(anchor="w", pady=(14, 2))
        SlideSlider(p_dash, 2, 50, 10, command=lambda v: self.mp_lbl.config(text=f"Max Players: {v}")).pack(anchor="w")

        # Discord, Access & Config Pages
        p_dsc = tk.Frame(self.body, bg="#0d0f14", padx=20, pady=18); self.pages["dsc"] = p_dsc
        for t, v, s in [("Webhook URL:", self.dc_hook, ""), ("Bot Token:", self.dc_tok, "*"), ("Channel ID:", self.dc_chan, ""), ("Admin User IDs (!cmd):", self.dc_admins, "")]:
            tk.Label(p_dsc, text=t, fg="#cbd5e1", bg="#0d0f14", font=("Sans", 9, "bold")).pack(anchor="w", pady=(6, 2))
            tk.Entry(p_dsc, textvariable=v, show=s, bg="#030305", fg="#00f5d4", insertbackground="white").pack(fill=tk.X, ipady=5)
        PillButton(p_dsc, text="💾 Save & Test Webhook", command=self.save_dc, bg="#16a34a").pack(anchor="w", pady=12)

        p_acc = tk.Frame(self.body, bg="#0d0f14", padx=20, pady=18); self.pages["acc"] = p_acc
        PillButton(p_acc, text="➕ Whitelist Gamertag", command=lambda: [n := simpledialog.askstring("Allowlist", "Gamertag:"), n and self.send(f"allowlist add \"{n}\"")][0], bg="#16a34a").pack(anchor="w", pady=6)
        PillButton(p_acc, text="🏠 TP All to Spawn", command=lambda: self.send("tp @a 0 100 0"), bg="#d97706").pack(anchor="w", pady=6)

        p_cfg = tk.Frame(self.body, bg="#0d0f14", padx=16, pady=14); self.pages["cfg"] = p_cfg
        self.cfg_t = tk.Text(p_cfg, bg="#030305", fg="#00f5d4", font=("Monospace", 9), bd=0); self.cfg_t.pack(fill=tk.BOTH, expand=True)
        PillButton(p_cfg, text="💾 Save server.properties", command=lambda: open(os.path.join(DIR, "server.properties"), "w").write(self.cfg_t.get("1.0", tk.END)), bg="#16a34a").pack(anchor="w", pady=(8, 0))
        self.show_page("con", 76)

    def show_page(self, key, target_y):
        for p in self.pages.values(): p.pack_forget()
        for k, b in self.nav_btns.items(): b.config(bg="#131722" if k == key else "#0a0c10", fg="#00f5d4" if k == key else "#cbd5e1")
        if key == "cfg" and os.path.exists(os.path.join(DIR, "server.properties")):
            self.cfg_t.delete("1.0", tk.END); self.cfg_t.insert("1.0", open(os.path.join(DIR, "server.properties")).read())
        self.pages[key].pack(fill=tk.BOTH, expand=True); self._slide_nav(target_y)
    def _slide_nav(self, ty):
        cy = self.nav_ind.winfo_y()
        if abs(cy - ty) < 2: self.nav_ind.place(x=0, y=ty); return
        self.nav_ind.place(x=0, y=int(cy + (ty - cy) * 0.45)); self.r.after(14, lambda: self._slide_nav(ty))
    def log(self, m): self.out.insert(tk.END, m + "\n"); self.out.see(tk.END)
    def send_cmd(self): c = self.cmd_e.get().strip(); self.cmd_e.delete(0, tk.END); self.send(c)
    def send(self, c):
        if c and self.proc and self.proc.poll() is None: self.proc.stdin.write(c + "\n"); self.proc.stdin.flush()
    def start_srv(self):
        if self.proc and self.proc.poll() is None: return
        exe = os.path.join(DIR, "bedrock_server")
        if not os.path.exists(exe): return self.log("[Error] bedrock_server binary not found.")
        self.proc = subprocess.Popen([exe], cwd=DIR, env={**os.environ, "LD_LIBRARY_PATH": DIR}, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
        self.st_lbl.config(text="● ONLINE", fg="#00ff87"); threading.Thread(target=self._read, daemon=True).start()
    def _read(self):
        for line in self.proc.stdout: self.r.after(0, lambda l=line.rstrip(): self.log(l))
        self.r.after(0, lambda: self.st_lbl.config(text="● OFFLINE", fg="#f43f5e"))
    def stop_srv(self): self.send("stop")
    def tog_dc(self, v): self.dc_on = v; self.save_dc(silent=True)
    def save_dc(self, silent=False):
        pc = load_pcfg(); pc.update({"dc_hook": self.dc_hook.get().strip(), "dc_tok": self.dc_tok.get().strip(), "dc_chan": self.dc_chan.get().strip(), "dc_admins": self.dc_admins.get().strip(), "dc_on": self.dc_on}); save_pcfg(pc)
        if not silent: self.send_dc("BedrockForge v25.0 Discord Bridge Connected!", force=True)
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
