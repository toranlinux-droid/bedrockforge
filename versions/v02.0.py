import os, re, time, shutil, zipfile, psutil, subprocess, threading, tkinter as tk
from datetime import datetime
from tkinter import scrolledtext, simpledialog, messagebox, ttk

DIR = os.path.expanduser("~/mcserver")
XDIR = os.path.expanduser("~/xbox")
BDIR = os.path.join(DIR, "backups")
os.makedirs(BDIR, exist_ok=True)

class Panel:
    def __init__(self, r):
        self.r, self.p, self.xp, self.t0, self.players = r, None, None, None, set()
        self.last_bak = time.time()
        r.title("ChromebookHost Pro")
        r.geometry("1080x680")
        r.configure(bg="#090d16")

        s = ttk.Style()
        s.theme_use("clam")
        s.configure("G.Horizontal.TProgressbar", troughcolor="#1e293b", background="#22c55e")
        s.configure("B.Horizontal.TProgressbar", troughcolor="#1e293b", background="#38bdf8")

        top = tk.Frame(r, bg="#0f172a", padx=18, pady=10)
        top.pack(fill=tk.X)
        tk.Label(top, text="⬡ CHROMEBOOKHOST PRO", fg="#38bdf8", bg="#0f172a", font=("Sans", 13, "bold")).pack(side=tk.LEFT)
        self.pill = tk.Label(top, text="● OFFLINE", fg="#f87171", bg="#1e293b", padx=10, pady=3, font=("Sans", 9, "bold"))
        self.pill.pack(side=tk.LEFT, padx=14)
        for t, c, fn in [("Settings", "#334155", self.show_set), ("Backups", "#7c3aed", self.show_bak), ("Copy IP", "#0284c7", self.copy_ip)]:
            tk.Button(top, text=t, command=fn, bg=c, fg="white", bd=0, padx=12, pady=5, font=("Sans", 9, "bold")).pack(side=tk.RIGHT, padx=4)

        deck = tk.Frame(r, bg="#090d16", padx=18, pady=10)
        deck.pack(fill=tk.X)
        for t, c, fn in [
            ("▶ START ALL", "#16a34a", self.start_all),
            ("↻ RESTART", "#d97706", self.restart),
            ("■ STOP ALL", "#dc2626", self.stop_all),
            ("💾 BACKUP", "#8b5cf6", self.backup),
            ("📍 Coords", "#1e293b", lambda: self.send("gamerule showcoordinates true")),
            ("🎒 KeepInv", "#1e293b", lambda: self.send("gamerule keepinventory true")),
            ("☀️ Day", "#1e293b", lambda: self.send("time set day")),
        ]:
            tk.Button(deck, text=t, command=fn, bg=c, fg="white", bd=0, padx=12, pady=7, font=("Sans", 9, "bold")).pack(side=tk.LEFT, padx=(0, 6))

        body = tk.Frame(r, bg="#090d16", padx=18)
        body.pack(fill=tk.BOTH, expand=True, pady=(0, 14))
        left = tk.Frame(body, bg="#090d16")
        left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 14))

        self.con = scrolledtext.ScrolledText(left, bg="#020617", fg="#e2e8f0", font=("Monospace", 9), bd=0, padx=10, pady=8, state=tk.DISABLED, height=16)
        self.con.pack(fill=tk.BOTH, expand=True)
        cbot = tk.Frame(left, bg="#1e293b", padx=8, pady=5)
        cbot.pack(fill=tk.X, pady=(0, 8))
        self.ent = tk.Entry(cbot, bg="#1e293b", fg="white", insertbackground="white", bd=0, font=("Monospace", 10))
        self.ent.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.ent.bind("<Return>", lambda e: self.send_ent())
        tk.Button(cbot, text="Run", command=self.send_ent, bg="#0284c7", fg="white", bd=0, padx=10).pack(side=tk.RIGHT)

        self.xcon = scrolledtext.ScrolledText(left, bg="#020617", fg="#4ade80", font=("Monospace", 8), bd=0, padx=10, pady=6, state=tk.DISABLED, height=6)
        self.xcon.pack(fill=tk.X)

        right = tk.Frame(body, bg="#090d16", width=275)
        right.pack(side=tk.RIGHT, fill=tk.Y)
        right.pack_propagate(False)

        net = tk.Frame(right, bg="#0f172a", padx=12, pady=8)
        net.pack(fill=tk.X, pady=(0, 8))
        tk.Label(net, text="your-tunnel.ply.gg:19132", fg="#38bdf8", bg="#0f172a", font=("Sans", 8, "bold")).pack(anchor="w")
        tk.Label(net, text="LAN: 127.0.0.1:19132", fg="#94a3b8", bg="#0f172a", font=("Sans", 8)).pack(anchor="w")
        self.l_pt = tk.Label(net, text="● Playit: ...", fg="#facc15", bg="#0f172a", font=("Sans", 8, "bold"))
        self.l_pt.pack(anchor="w")
        self.l_xb = tk.Label(net, text="● Xbox: Offline", fg="#f87171", bg="#0f172a", font=("Sans", 8, "bold"))
        self.l_xb.pack(anchor="w")

        hw = tk.Frame(right, bg="#0f172a", padx=12, pady=8)
        hw.pack(fill=tk.X, pady=(0, 8))
        self.l_up = tk.Label(hw, text="Uptime: Offline", fg="white", bg="#0f172a", font=("Sans", 8, "bold"))
        self.l_up.pack(anchor="w")
        self.l_cpu = tk.Label(hw, text="CPU: 0%", fg="#94a3b8", bg="#0f172a", font=("Sans", 8))
        self.l_cpu.pack(anchor="w")
        self.b_cpu = ttk.Progressbar(hw, style="G.Horizontal.TProgressbar", mode="determinate")
        self.b_cpu.pack(fill=tk.X, pady=2)
        self.l_ram = tk.Label(hw, text="RAM: 0 MiB", fg="#94a3b8", bg="#0f172a", font=("Sans", 8))
        self.l_ram.pack(anchor="w")
        self.b_ram = ttk.Progressbar(hw, style="B.Horizontal.TProgressbar", mode="determinate")
        self.b_ram.pack(fill=tk.X, pady=2)

        pl = tk.Frame(right, bg="#0f172a", padx=12, pady=8)
        pl.pack(fill=tk.BOTH, expand=True)
        self.l_pl = tk.Label(pl, text="ONLINE PLAYERS (0)", fg="#38bdf8", bg="#0f172a", font=("Sans", 8, "bold"))
        self.l_pl.pack(anchor="w")
        self.plist = tk.Listbox(pl, bg="#020617", fg="#4ade80", bd=0, highlightthickness=0, font=("Sans", 10, "bold"))
        self.plist.pack(fill=tk.BOTH, expand=True, pady=6)
        pb = tk.Frame(pl, bg="#0f172a")
        pb.pack(fill=tk.X)
        for m, col in [("op", "#0284c7"), ("kick", "#d97706"), ("ban", "#dc2626")]:
            tk.Button(pb, text=m.upper(), command=lambda x=m: self.act(x), bg=col, fg="white", bd=0, pady=4, font=("Sans", 8, "bold")).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)
        self.tick()

    def copy_ip(self):
        self.r.clipboard_clear()
        self.r.clipboard_append("your-tunnel.ply.gg:19132")
        self.log(self.con, "[PANEL] Copied your-tunnel.ply.gg:19132\n")

    def log(self, box, t):
        box.config(state=tk.NORMAL)
        box.insert(tk.END, t)
        box.see(tk.END)
        box.config(state=tk.DISABLED)

    def start_all(self):
        if not (self.p and self.p.poll() is None):
            self.players.clear(); self.ref_pl(); self.last_bak = time.time()
            env = os.environ.copy(); env["LD_LIBRARY_PATH"] = "."
            self.p = subprocess.Popen(["./bedrock_server"], cwd=DIR, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
            self.t0 = time.time()
            threading.Thread(target=self.read_srv, daemon=True).start()
        self.r.after(2000, self.start_xb)

    def start_xb(self):
        jar = os.path.join(XDIR, "MCXboxBroadcastStandalone.jar")
        if os.path.exists(jar) and not (self.xp and self.xp.poll() is None):
            self.xp = subprocess.Popen(["java", "-jar", jar], cwd=XDIR, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
            threading.Thread(target=self.read_xb, daemon=True).start()

    def stop_all(self):
        self.send("stop")
        if self.xp and self.xp.poll() is None:
            self.xp.terminate(); self.xp = None

    def restart(self):
        self.backup(); self.stop_all(); self.r.after(2500, self.start_all)

    def read_srv(self):
        for l in self.p.stdout:
            m1, m2 = re.search(r"Player connected:\s*([^,]+),", l), re.search(r"Player disconnected:\s*([^,]+),", l)
            if m1: self.players.add(m1.group(1).strip()); self.r.after(0, self.ref_pl)
            if m2: self.players.discard(m2.group(1).strip()); self.r.after(0, self.ref_pl)
            self.r.after(0, self.log, self.con, l)
        self.t0 = None; self.players.clear(); self.r.after(0, self.ref_pl)

    def read_xb(self):
        for l in self.xp.stdout:
            self.r.after(0, self.log, self.xcon, l)

    def ref_pl(self):
        self.plist.delete(0, tk.END)
        for pl in sorted(self.players): self.plist.insert(tk.END, pl)
        self.l_pl.config(text=f"ONLINE PLAYERS ({len(self.players)})")

    def act(self, m):
        sel = self.plist.curselection()
        n = self.plist.get(sel) if sel else simpledialog.askstring(m.upper(), "Exact Gamertag:")
        if not n: return
        if m == "op": self.send(f'op "{n}"')
        elif m == "kick": self.send(f'kick "{n}" Kicked')
        elif m == "ban": self.send(f'kick "{n}" Banned'); self.send(f'ban "{n}"')

    def send(self, c):
        if self.p and self.p.poll() is None:
            self.p.stdin.write(c + "\n"); self.p.stdin.flush(); self.log(self.con, f"> {c}\n")
            if c == "time set day": self.p.stdin.write("weather clear\n"); self.p.stdin.flush()

    def send_ent(self):
        c = self.ent.get().strip()
        if c: self.ent.delete(0, tk.END); self.send(c)

    def backup(self):
        wp = os.path.join(DIR, "worlds")
        if not os.path.exists(wp): return
        if self.p and self.p.poll() is None: self.send("save hold")
        out = os.path.join(BDIR, f"backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.zip")
        def _z():
            time.sleep(1)
            with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
                for rd, _, fs in os.walk(wp):
                    for f in fs: zf.write(os.path.join(rd, f), os.path.relpath(os.path.join(rd, f), DIR))
            if self.p and self.p.poll() is None: self.r.after(0, lambda: self.send("save resume"))
            self.r.after(0, lambda: self.log(self.con, f"[PANEL] Saved {os.path.basename(out)}\n"))
        threading.Thread(target=_z, daemon=True).start()

    def show_bak(self):
        fs = sorted(os.listdir(BDIR), reverse=True)
        messagebox.showinfo("Backups", "\n".join(fs[:12]) if fs else "No backups yet.")

    def show_set(self):
        w = tk.Toplevel(self.r); w.title("server.properties"); w.geometry("600x450")
        t = scrolledtext.ScrolledText(w, bg="#020617", fg="#e2e8f0", font=("Monospace", 10)); t.pack(fill=tk.BOTH, expand=True)
        p = os.path.join(DIR, "server.properties"); t.insert("1.0", open(p).read())
        tk.Button(w, text="Save & Restart", bg="#0284c7", fg="white", command=lambda: [open(p, "w").write(t.get("1.0", tk.END)), w.destroy(), self.restart()]).pack(fill=tk.X)

    def tick(self):
        pt = subprocess.call(["systemctl", "is-active", "--quiet", "playit"]) == 0
        self.l_pt.config(text="● Playit: Active" if pt else "● Playit: Stopped", fg="#4ade80" if pt else "#f87171")
        xb = self.xp is not None and self.xp.poll() is None
        self.l_xb.config(text="● Xbox: Broadcasting" if xb else "● Xbox: Offline", fg="#4ade80" if xb else "#f87171")
        if self.p and self.p.poll() is None and self.t0:
            self.pill.config(text="● ONLINE", fg="#4ade80")
            s = int(time.time() - self.t0)
            self.l_up.config(text=f"Uptime: {s//3600}h {(s%3600)//60}m {s%60}s")
            if time.time() - self.last_bak > 1800: self.last_bak = time.time(); self.backup()
            try:
                pr = psutil.Process(self.p.pid)
                cpu = min(pr.cpu_percent(), 100.0); ram = pr.memory_info().rss / 1048576
                self.l_cpu.config(text=f"CPU: {cpu:.1f}%"); self.b_cpu["value"] = cpu
                self.l_ram.config(text=f"RAM: {ram:.0f} / 6300 MiB"); self.b_ram["value"] = (ram / 6300) * 100
            except: pass
        else:
            self.pill.config(text="● OFFLINE", fg="#f87171")
            self.l_up.config(text="Uptime: Offline"); self.b_cpu["value"] = 0; self.b_ram["value"] = 0
        self.r.after(1000, self.tick)

r = tk.Tk(); Panel(r); r.mainloop()
