import os, re, time, json, shutil, zipfile, psutil, urllib.request, subprocess, threading, tkinter as tk
from datetime import datetime
from tkinter import scrolledtext, simpledialog, messagebox, ttk

DIR = os.path.expanduser("~/mcserver")
XDIR = os.path.expanduser("~/xbox")
BDIR = os.path.join(DIR, "backups")
os.makedirs(BDIR, exist_ok=True)

class PillButton(tk.Canvas):
    def __init__(self, parent, text, command, bg="#161922", fg="white", radius=16, padx=14, pady=7, font=("Sans", 9, "bold")):
        self.cmd, self.bg_col, self.fg_col, self.rad = command, bg, fg, radius
        tmp = tk.Label(parent, text=text, font=font)
        w = tmp.winfo_reqwidth() + padx * 2
        h = tmp.winfo_reqheight() + pady * 2
        tmp.destroy()
        pbg = parent.cget("bg") if "bg" in parent.keys() else "#050507"
        super().__init__(parent, width=w, height=h, bg=pbg, highlightthickness=0, cursor="hand2")
        self._draw(bg)
        self.create_text(w // 2, h // 2, text=text, fill=fg, font=font)
        self.bind("<Button-1>", lambda e: self.cmd() if self.cmd else None)
        self.bind("<Enter>", lambda e: self._draw(self._lighten(bg)))
        self.bind("<Leave>", lambda e: self._draw(bg))

    def _lighten(self, hx):
        c = [min(255, int(hx[i:i+2], 16) + 22) for i in (1, 3, 5)]
        return f"#{c[0]:02x}{c[1]:02x}{c[2]:02x}"

    def _draw(self, col):
        self.delete("pill")
        w, h, r = int(self["width"]), int(self["height"]), self.rad
        pts = [r,0, w-r,0, w,0, w,r, w,h-r, w,h, w-r,h, r,h, 0,h, 0,h-r, 0,r, 0,0]
        self.create_polygon(pts, smooth=True, fill=col, tags="pill")
        self.tag_lower("pill")

class UltimatePanel:
    def __init__(self, r):
        self.r, self.p, self.xp, self.t0, self.players = r, None, None, None, set()
        self.last_bak = time.time()
        r.title("ChromebookHost Ultimate v3.0 // Command Center")
        r.geometry("1180x740")
        r.configure(bg="#050507")

        st = ttk.Style()
        st.theme_use("clam")
        st.configure("G.Horizontal.TProgressbar", troughcolor="#161922", background="#00ff87")
        st.configure("B.Horizontal.TProgressbar", troughcolor="#161922", background="#00f5d4")
        st.configure("P.Horizontal.TProgressbar", troughcolor="#161922", background="#a855f7")

        # Top Navbar
        top = tk.Frame(r, bg="#0d0f14", padx=22, pady=13)
        top.pack(fill=tk.X)
        tk.Label(top, text="⬡ CHROMEBOOKHOST ULTIMATE", fg="#00f5d4", bg="#0d0f14", font=("Sans", 13, "bold")).pack(side=tk.LEFT)
        self.pill = tk.Label(top, text="● OFFLINE", fg="#f87171", bg="#161922", padx=14, pady=6, font=("Sans", 9, "bold"))
        self.pill.pack(side=tk.LEFT, padx=14)

        for t, c, fn in [
            ("🔄 Update MC", "#0284c7", self.update_mc),
            ("📢 Announce", "#db2777", self.announce),
            ("📋 Copy IP", "#0d9488", self.copy_ip),
        ]:
            PillButton(top, text=t, command=fn, bg=c, fg="white", padx=15, pady=8, font=("Sans", 9, "bold")).pack(side=tk.RIGHT, padx=4)

        # Navigation Tabs
        nav = tk.Frame(r, bg="#161922", padx=18)
        nav.pack(fill=tk.X)
        self.tabs = {}
        for key, label in [("con", "🖥️ Consoles & Commands"), ("bak", "📦 Backups & Restore"), ("cfg", "⚙️ server.properties"), ("donut", "🎮 In-Game Commands")]:
            b = PillButton(nav, text=label, command=lambda k=key: self.show_tab(k), bg="#161922", fg="#e2e8f0", padx=18, pady=11, font=("Sans", 9, "bold"))
            b.pack(side=tk.LEFT)
            self.tabs[key] = b

        # Power & Quick Actions Bar
        deck = tk.Frame(r, bg="#050507", padx=22, pady=13)
        deck.pack(fill=tk.X)
        for t, c, fn in [
            ("▶ START ALL", "#16a34a", self.start_all),
            ("↻ RESTART", "#d97706", self.restart),
            ("■ STOP ALL", "#ff2a6d", self.stop_all),
            ("💾 BACKUP", "#9b5de5", self.backup),
            ("📍 Coords", "#161922", lambda: self.send("gamerule showcoordinates true")),
            ("🎒 KeepInv", "#161922", lambda: self.send("gamerule keepinventory true")),
            ("☀️ Day", "#161922", lambda: self.send("time set day")),
            ("⚔️ Hard", "#161922", lambda: self.send("difficulty hard")),
            ("🕊️ Peaceful", "#161922", lambda: self.send("difficulty peaceful")),
        ]:
            PillButton(deck, text=t, command=fn, bg=c, fg="white", padx=14, pady=9, font=("Sans", 9, "bold")).pack(side=tk.LEFT, padx=(0, 5))

        # Main Workspace + Right Sidebar
        body = tk.Frame(r, bg="#050507", padx=18)
        body.pack(fill=tk.BOTH, expand=True, pady=(0, 14))
        self.left = tk.Frame(body, bg="#050507")
        self.left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 14))

        self.right = tk.Frame(body, bg="#050507", width=290)
        self.right.pack(side=tk.RIGHT, fill=tk.Y)
        self.right.pack_propagate(False)

        # Tab 1: Dual Consoles
        self.f_con = tk.Frame(self.left, bg="#050507")
        self.con = scrolledtext.ScrolledText(self.f_con, bg="#030305", fg="#e2e8f0", font=("Monospace", 9), padx=14, pady=11, state=tk.DISABLED, height=16)
        self.con.pack(fill=tk.BOTH, expand=True)
        cbot = tk.Frame(self.f_con, bg="#161922", padx=12, pady=8)
        cbot.pack(fill=tk.X, pady=(0, 8))
        tk.Label(cbot, text="❯", fg="#00f5d4", bg="#161922", font=("Monospace", 10, "bold")).pack(side=tk.LEFT, padx=(2, 6))
        self.ent = tk.Entry(cbot, bg="#161922", fg="white", insertbackground="white", font=("Monospace", 10))
        self.ent.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.ent.bind("<Return>", lambda e: self.send_ent())
        PillButton(cbot, text="Send", command=self.send_ent, bg="#0284c7", fg="white", padx=12, font=("Sans", 9, "bold")).pack(side=tk.RIGHT)

        xhdr = tk.Frame(self.f_con, bg="#161922")
        xhdr.pack(fill=tk.X)
        tk.Label(xhdr, text="🎮 XBOX FRIENDS BROADCAST LOG", fg="#4ade80", bg="#161922", padx=14, pady=6, font=("Sans", 9, "bold")).pack(side=tk.LEFT)
        PillButton(xhdr, text="Toggle Xbox Only", command=self.toggle_xb, bg="#334155", fg="white", padx=12, pady=4, font=("Sans", 8)).pack(side=tk.RIGHT, padx=10, pady=5)
        self.xcon = scrolledtext.ScrolledText(self.f_con, bg="#030305", fg="#4ade80", font=("Monospace", 8), padx=14, pady=9, state=tk.DISABLED, height=6)
        self.xcon.pack(fill=tk.X)

        for w in (self.con, self.xcon):
            for tag, col in [("info", "#94a3b8"), ("warn", "#facc15"), ("err", "#f87171"), ("join", "#4ade80"), ("cmd", "#00f5d4")]:
                w.tag_config(tag, foreground=col)

        # Tab 2: Backups & Restore
        self.f_bak = tk.Frame(self.left, bg="#0d0f14", padx=18, pady=17)
        tk.Label(self.f_bak, text="📦 WORLD BACKUP & ONE-CLICK RESTORE MANAGER", fg="#00f5d4", bg="#0d0f14", font=("Sans", 11, "bold")).pack(anchor="w", pady=(0, 8))
        self.blist = tk.Listbox(self.f_bak, bg="#030305", fg="#e2e8f0", font=("Monospace", 10), highlightthickness=0)
        self.blist.pack(fill=tk.BOTH, expand=True, pady=(0, 10))
        bb = tk.Frame(self.f_bak, bg="#0d0f14")
        bb.pack(fill=tk.X)
        PillButton(bb, text="💾 Create Backup Now", command=self.backup, bg="#9b5de5", fg="white", padx=16, pady=9, font=("Sans", 9, "bold")).pack(side=tk.LEFT, padx=(0, 8))
        PillButton(bb, text="⏪ Restore Selected Backup", command=self.restore_bak, bg="#d97706", fg="white", padx=16, pady=9, font=("Sans", 9, "bold")).pack(side=tk.LEFT, padx=(0, 8))
        PillButton(bb, text="🗑️ Delete Selected", command=self.del_bak, bg="#ff2a6d", fg="white", padx=16, pady=9, font=("Sans", 9, "bold")).pack(side=tk.RIGHT)

        # Tab 3: Config Editor
        self.f_cfg = tk.Frame(self.left, bg="#0d0f14", padx=18, pady=17)
        tk.Label(self.f_cfg, text="⚙️ SERVER.PROPERTIES EDITOR", fg="#00f5d4", bg="#0d0f14", font=("Sans", 11, "bold")).pack(anchor="w", pady=(0, 8))
        self.cfg_txt = scrolledtext.ScrolledText(self.f_cfg, bg="#030305", fg="#e2e8f0", font=("Monospace", 10))
        self.cfg_txt.pack(fill=tk.BOTH, expand=True, pady=(0, 10))
        PillButton(self.f_cfg, text="💾 Save & Restart Server", command=self.save_cfg, bg="#16a34a", fg="white", padx=18, pady=11, font=("Sans", 9, "bold")).pack(fill=tk.X)

        # Tab 4: DonutCore Reference
        self.f_donut = tk.Frame(self.left, bg="#0d0f14", padx=20, pady=19)
        tk.Label(self.f_donut, text="🎮 IN-GAME SLASH COMMANDS", fg="#f472b6", bg="#0d0f14", font=("Sans", 12, "bold")).pack(anchor="w", pady=(0, 10))
        guide = (
            "Players can type these slash commands directly in Minecraft chat:\n\n"
            "  /rtp                     - Random teleport up to 8,000 blocks\n"
            "  /sethome <name>          - Save up to 3 home locations\n"
            "  /home <name> | /delhome  - Warp to or delete a saved home\n"
            "  /spawn | /setspawn (OP)  - Teleport to or set server spawn\n"
            "  /tpa <player>            - Request to teleport to a friend\n"
            "  /tpahere <player>        - Ask a friend to teleport to you\n"
            "  /tpaccept | /tpdeny      - Accept or decline teleport requests\n"
            "  /bal | /pay <player> <$> - Check money/shards or pay players\n"
            "  /shop <item> [qty]       - Buy diamonds, netherite, totems, gapples\n"
            "  /sell                    - Sell held ores/ingots/cobble for cash\n"
            "  /ah | /ah sell <price>   - Player Auction House listings\n"
            "  /afk                     - Toggle AFK mode (+1 Shard every minute)\n"
            "  /stats | /ping           - View kills, deaths, money, and TPS"
        )
        tk.Label(self.f_donut, text=guide, fg="#e2e8f0", bg="#030305", font=("Monospace", 10), justify=tk.LEFT, padx=18, pady=17, anchor="nw").pack(fill=tk.BOTH, expand=True)

        # Right Sidebar Cards
        net = tk.Frame(self.right, bg="#0d0f14", padx=16, pady=13)
        net.pack(fill=tk.X, pady=(0, 8))
        tk.Label(net, text="🌐 NETWORK & TUNNELS", fg="#00f5d4", bg="#0d0f14", font=("Sans", 9, "bold")).pack(anchor="w", pady=(0, 4))
        tk.Label(net, text="your-tunnel.ply.gg:19132", fg="#f8fafc", bg="#0d0f14", font=("Sans", 9, "bold")).pack(anchor="w")
        tk.Label(net, text="LAN: 127.0.0.1:19132", fg="#94a3b8", bg="#0d0f14", font=("Sans", 8)).pack(anchor="w", pady=(0, 4))
        self.l_pt = tk.Label(net, text="● Playit: ...", fg="#facc15", bg="#0d0f14", font=("Sans", 9, "bold"))
        self.l_pt.pack(anchor="w")
        self.l_xb = tk.Label(net, text="● Xbox: Offline", fg="#f87171", bg="#0d0f14", font=("Sans", 9, "bold"))
        self.l_xb.pack(anchor="w")

        hw = tk.Frame(self.right, bg="#0d0f14", padx=16, pady=13)
        hw.pack(fill=tk.X, pady=(0, 8))
        tk.Label(hw, text="📊 TELEMETRY", fg="#00f5d4", bg="#0d0f14", font=("Sans", 9, "bold")).pack(anchor="w", pady=(0, 4))
        self.l_up = tk.Label(hw, text="Uptime: Offline", fg="white", bg="#0d0f14", font=("Sans", 9, "bold"))
        self.l_up.pack(anchor="w")
        self.l_cpu = tk.Label(hw, text="CPU: 0%", fg="#94a3b8", bg="#0d0f14", font=("Sans", 8))
        self.l_cpu.pack(anchor="w")
        self.b_cpu = ttk.Progressbar(hw, style="G.Horizontal.TProgressbar", mode="determinate")
        self.b_cpu.pack(fill=tk.X, pady=2)
        self.l_ram = tk.Label(hw, text="RAM: 0 MiB", fg="#94a3b8", bg="#0d0f14", font=("Sans", 8))
        self.l_ram.pack(anchor="w")
        self.b_ram = ttk.Progressbar(hw, style="B.Horizontal.TProgressbar", mode="determinate")
        self.b_ram.pack(fill=tk.X, pady=2)
        self.l_dsk = tk.Label(hw, text="Disk: 0 / 25 GiB", fg="#94a3b8", bg="#0d0f14", font=("Sans", 8))
        self.l_dsk.pack(anchor="w")
        self.b_dsk = ttk.Progressbar(hw, style="P.Horizontal.TProgressbar", mode="determinate")
        self.b_dsk.pack(fill=tk.X, pady=2)

        pl = tk.Frame(self.right, bg="#0d0f14", padx=16, pady=13)
        pl.pack(fill=tk.BOTH, expand=True)
        self.l_pl = tk.Label(pl, text="👥 PLAYERS (0)", fg="#00f5d4", bg="#0d0f14", font=("Sans", 9, "bold"))
        self.l_pl.pack(anchor="w")
        self.plist = tk.Listbox(pl, bg="#030305", fg="#4ade80", highlightthickness=0, font=("Sans", 10, "bold"))
        self.plist.pack(fill=tk.BOTH, expand=True, pady=6)
        pb1 = tk.Frame(pl, bg="#0d0f14")
        pb1.pack(fill=tk.X, pady=(0, 4))
        for m, col in [("op", "#0284c7"), ("deop", "#475569"), ("kick", "#d97706"), ("ban", "#ff2a6d")]:
            PillButton(pb1, text=m.upper(), command=lambda x=m: self.act(x), bg=col, fg="white", pady=4, font=("Sans", 7, "bold")).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=1)

        self.show_tab("con")
        self.r.protocol("WM_DELETE_WINDOW", self.on_close)
        self.tick()

    def on_close(self):
        try:
            self.stop_all()
        except Exception:
            pass
        self.r.after(400, self.r.destroy)

    def show_tab(self, key):
        for f in (self.f_con, self.f_bak, self.f_cfg, self.f_donut): f.pack_forget()
        for k, b in self.tabs.items(): b.config(bg="#0284c7" if k == key else "#161922")
        if key == "con": self.f_con.pack(fill=tk.BOTH, expand=True)
        elif key == "bak": self.ref_bak(); self.f_bak.pack(fill=tk.BOTH, expand=True)
        elif key == "cfg":
            self.cfg_txt.delete("1.0", tk.END)
            self.cfg_txt.insert("1.0", open(os.path.join(DIR, "server.properties")).read())
            self.f_cfg.pack(fill=tk.BOTH, expand=True)
        elif key == "donut": self.f_donut.pack(fill=tk.BOTH, expand=True)

    def copy_ip(self):
        self.r.clipboard_clear(); self.r.clipboard_append("your-tunnel.ply.gg:19132")
        self.log(self.con, "[PANEL] Copied your-tunnel.ply.gg:19132\n", "join")

    def announce(self):
        msg = simpledialog.askstring("Server Announcement", "Message to broadcast in gold chat:")
        if msg: self.send(f'tellraw @a {{"rawtext":[{{"text":"§6§l[ANNOUNCEMENT] §f{msg}"}}]}}')

    def log(self, box, t, tag=None):
        if not tag:
            tag = "err" if "ERROR" in t else "warn" if "WARN" in t else "join" if ("Player " in t or "Auth" in t or "Session" in t) else "info"
        box.config(state=tk.NORMAL); box.insert(tk.END, t, tag); box.see(tk.END); box.config(state=tk.DISABLED)

    def start_all(self):
        if not (self.p and self.p.poll() is None):
            self.players.clear(); self.ref_pl(); self.last_bak = time.time()
            env = os.environ.copy(); env["LD_LIBRARY_PATH"] = "."
            self.p = subprocess.Popen(["./bedrock_server"], cwd=DIR, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
            self.t0 = time.time(); threading.Thread(target=self.read_srv, daemon=True).start()
        self.r.after(2000, self.start_xb)

    def start_xb(self):
        jar = os.path.join(XDIR, "MCXboxBroadcastStandalone.jar")
        if os.path.exists(jar) and not (self.xp and self.xp.poll() is None):
            self.xp = subprocess.Popen(["java", "-jar", jar], cwd=XDIR, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
            threading.Thread(target=self.read_xb, daemon=True).start()

    def toggle_xb(self):
        if self.xp and self.xp.poll() is None: self.xp.terminate(); self.xp = None
        else: self.start_xb()

    def stop_all(self):
        self.send("stop")
        if self.xp and self.xp.poll() is None: self.xp.terminate(); self.xp = None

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
        for l in self.xp.stdout: self.r.after(0, self.log, self.xcon, l)

    def ref_pl(self):
        self.plist.delete(0, tk.END)
        for pl in sorted(self.players): self.plist.insert(tk.END, pl)
        self.l_pl.config(text=f"👥 PLAYERS ({len(self.players)})")

    def act(self, m):
        sel = self.plist.curselection()
        n = self.plist.get(sel) if sel else simpledialog.askstring(m.upper(), "Exact Gamertag:")
        if not n: return
        if m == "op": self.send(f'op "{n}"')
        elif m == "deop": self.send(f'deop "{n}"')
        elif m == "kick": self.send(f'kick "{n}" Kicked by admin')
        elif m == "ban": self.send(f'kick "{n}" Banned'); self.send(f'ban "{n}"')

    def send(self, c):
        if self.p and self.p.poll() is None:
            self.p.stdin.write(c + "\n"); self.p.stdin.flush(); self.log(self.con, f"> {c}\n", "cmd")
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
            self.r.after(0, lambda: [self.log(self.con, f"[PANEL] Saved {os.path.basename(out)}\n", "join"), self.ref_bak()])
        threading.Thread(target=_z, daemon=True).start()

    def ref_bak(self):
        self.blist.delete(0, tk.END)
        for f in sorted(os.listdir(BDIR), reverse=True):
            sz = os.path.getsize(os.path.join(BDIR, f)) / 1048576
            self.blist.insert(tk.END, f"{f}  ({sz:.1f} MB)")

    def restore_bak(self):
        if self.p and self.p.poll() is None:
            messagebox.showwarning("Stop First", "Click STOP ALL before restoring a backup!"); return
        sel = self.blist.curselection()
        if not sel: return
        fname = self.blist.get(sel).split("  (")[0]
        if messagebox.askyesno("Confirm Restore", f"Restore {fname}? Current world will be overwritten."):
            shutil.rmtree(os.path.join(DIR, "worlds"), ignore_errors=True)
            with zipfile.ZipFile(os.path.join(BDIR, fname), "r") as zf: zf.extractall(DIR)
            messagebox.showinfo("Restored", "World restored cleanly!")

    def del_bak(self):
        sel = self.blist.curselection()
        if not sel: return
        fname = self.blist.get(sel).split("  (")[0]
        os.remove(os.path.join(BDIR, fname)); self.ref_bak()

    def save_cfg(self):
        open(os.path.join(DIR, "server.properties"), "w").write(self.cfg_txt.get("1.0", tk.END))
        self.restart(); self.show_tab("con")

    def update_mc(self):
        if self.p and self.p.poll() is None:
            messagebox.showwarning("Stop First", "Click STOP ALL before updating!"); return
        self.log(self.con, "[UPDATE] Checking Mojang API...\n", "cmd")
        def _u():
            try:
                import base64
                api = base64.b64decode("aHR0cHM6Ly9uZXQtc2Vjb25kYXJ5LndlYi5taW5lY3JhZnQtc2VydmljZXMubmV0L2FwaS92MS4wL2Rvd25sb2FkL2xpbmtz").decode()
                d = json.loads(urllib.request.urlopen(api).read())
                url = [x["downloadUrl"] for x in d["result"]["links"] if x["downloadType"] == "serverBedrockLinux"][0]
                subprocess.check_call(["curl", "-fLs", "-A", "Mozilla/5.0", url, "-o", os.path.join(DIR, "update.zip")])
                subprocess.check_call(["unzip", "-oq", "update.zip", "-x", "server.properties", "allowlist.json", "permissions.json"], cwd=DIR)
                os.remove(os.path.join(DIR, "update.zip")); os.chmod(os.path.join(DIR, "bedrock_server"), 0o755)
                self.r.after(0, lambda: self.log(self.con, "[UPDATE] Updated cleanly!\n", "join"))
            except Exception as e:
                self.r.after(0, lambda: self.log(self.con, f"[UPDATE ERROR] {e}\n", "err"))
        threading.Thread(target=_u, daemon=True).start()

    def tick(self):
        pt = subprocess.call(["systemctl", "is-active", "--quiet", "playit"]) == 0
        self.l_pt.config(text="● Playit: Active" if pt else "● Playit: Stopped", fg="#4ade80" if pt else "#f87171")
        xb = self.xp is not None and self.xp.poll() is None
        self.l_xb.config(text="● Xbox: Broadcasting" if xb else "● Xbox: Offline", fg="#4ade80" if xb else "#f87171")
        u, _, tot = shutil.disk_usage(DIR)
        self.l_dsk.config(text=f"Disk: {u/1073741824:.1f} / {tot/1073741824:.1f} GiB")
        self.b_dsk["value"] = (u / tot) * 100
        if self.p and self.p.poll() is None and self.t0:
            self.pill.config(text="● ONLINE", fg="#4ade80")
            s = int(time.time() - self.t0)
            self.l_up.config(text=f"Uptime: {s//3600}h {(s%3600)//60}m {s%60}s")
            if self.auto_bak_var.get() and time.time() - self.last_bak > 1800: self.last_bak = time.time(); self.backup()
            if self.auto_ann_var.get() and time.time() - self.last_ann > 900:
                self.last_ann = time.time(); self.send('tellraw @a {"rawtext":[{"text":"§b[TIP] §fType §e/donuthelp §ffor RTP, Homes, Shop, AH & TPA!"}]}')
            if self.auto_rst_var.get() and s > 21600: self.restart()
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

r = tk.Tk(); UltimatePanel(r); r.mainloop()
