#!/usr/bin/env python3
import os, sys, io, json, time, shutil, base64, urllib.request, subprocess, threading
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog, filedialog
from PIL import Image, ImageDraw

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
DIR = ROOT_DIR
SERVERS_DIR = os.path.expanduser("~/bedrockforge_servers")
os.makedirs(SERVERS_DIR, exist_ok=True)
_CACHE = {}

THEMES = {
    "Cyber Teal": ("#050507", "#0a0c10", "#0d0f14", "#00f5d4", "#1e2433"),
    "Emerald Creeper": ("#040806", "#08120c", "#0c1a12", "#10b981", "#1b3326"),
    "Amethyst Purple": ("#07050a", "#0e0a14", "#140f1d", "#a855f7", "#291d3a"),
    "Crimson Nether": ("#090405", "#14080a", "#1c0c10", "#f43f5e", "#381820"),
    "Gold Bastion": ("#080704", "#120f08", "#1a160c", "#f59e0b", "#362d18"),
}
LANGS = {
    "EN": ("Console","Sliders","Discord","Access","Backups","Add-Ons","World","Config"),
    "ES": ("Consola","Controles","Discord","Acceso","Copias","Mods","Mundo","Ajustes"),
    "FR": ("Console","Réglages","Discord","Accès","Sauvegardes","Mods","Monde","Config"),
    "DE": ("Konsole","Regler","Discord","Zugang","Backups","Mods","Welt","Config"),
    "PT": ("Console","Controles","Discord","Acesso","Backups","Mods","Mundo","Config"),
    "IT": ("Console","Controlli","Discord","Accesso","Backup","Mod","Mondo","Config"),
    "NL": ("Console","Regelaars","Discord","Toegang","Back-ups","Mods","Wereld","Config"),
    "PL": ("Konsola","Suwaki","Discord","Dostęp","Kopie","Mody","Świat","Opcje"),
    "SV": ("Konsol","Reglage","Discord","Åtkomst","Backuper","Moddar","Värld","Konfig"),
    "NO": ("Konsoll","Brytere","Discord","Tilgang","Backups","Mods","Verden","Konfig"),
    "DA": ("Konsol","Kontrol","Discord","Adgang","Backups","Mods","Verden","Konfig"),
    "FI": ("Konsoli","Säätimet","Discord","Pääsy","Varmuusk.","Modit","Maailma","Asetukset"),
    "TR": ("Konsol","Ayarlar","Discord","Erişim","Yedekler","Modlar","Dünya","Yapıland."),
    "RU": ("Консоль","Слайдеры","Discord","Доступ","Бэкапы","Моды","Мир","Конфиг"),
    "UK": ("Консоль","Слайдери","Discord","Доступ","Бекапи","Моди","Світ","Конфіг"),
    "JA": ("コンソール","設定バー","Discord","アクセス","バックアップ","アドオン","ワールド","構成"),
    "KO": ("콘솔","슬라이더","Discord","접근제어","백업","애드온","월드","설정"),
    "ZH": ("控制台","滑块设置","Discord","权限雷达","备份","模组中心","世界","配置"),
    "HI": ("कंसोल","स्लाइडर","Discord","एक्सेस","बैकअप","मॉड्स","वर्ल्ड","कॉन्फ़िग"),
    "AR": ("الطرفية","التحكم","ديسكورد","الوصول","النسخ","الإضافات","العالم","الإعدادات"),
    "VI": ("Bảng lệnh","Thanh trượt","Discord","Truy cập","Sao lưu","Mod","Thế giới","Cấu hình"),
    "ID": ("Konsol","Kontrol","Discord","Akses","Cadangan","Mod","Dunia","Konfig"),
    "CS": ("Konzole","Posuvníky","Discord","Přístup","Zálohy","Módy","Svět","Konfig"),
    "RO": ("Consolă","Glisoare","Discord","Acces","Backup","Moduri","Lume","Config"),
}

def make_rr(w, h, r, fill, bg, outline=None, ow=0):
    k = (w, h, r, fill, bg, outline, ow)
    if k in _CACHE: return _CACHE[k]
    S = 4; im = Image.new("RGBA", (w*S, h*S), bg); d = ImageDraw.Draw(im)
    d.rounded_rectangle([ow*S//2, ow*S//2, w*S-ow*S//2-1, h*S-ow*S//2-1], radius=r*S, fill=fill, outline=outline, width=ow*S)
    buf = io.BytesIO(); im.resize((w, h), Image.LANCZOS).save(buf, format="PNG")
    p = tk.PhotoImage(data=buf.getvalue()); _CACHE[k] = p; return p

def load_pcfg():
    try: return json.load(open(os.path.join(ROOT_DIR, "panel_config.json")))
    except Exception: return {}

def save_pcfg(d):
    try: json.dump(d, open(os.path.join(ROOT_DIR, "panel_config.json"), "w"), indent=2)
    except Exception: pass

class RoundedEntry(tk.Canvas):
    def __init__(self, master, textvariable=None, show="", w=420, h=36, bg="#030305", parent_bg="#0d0f14", fg="#00f5d4", border="#1e2433"):
        super().__init__(master, width=w, height=h, bg=parent_bg, highlightthickness=0, bd=0)
        self.img = make_rr(w, h, 12, bg, parent_bg, border, 1); self.create_image(0, 0, anchor="nw", image=self.img)
        self.ent = tk.Entry(self, textvariable=textvariable, show=show, bg=bg, fg=fg, insertbackground="white", font=("Monospace", 10), bd=0, highlightthickness=0)
        self.create_window(12, h//2, anchor="w", window=self.ent, width=w-24)

class PillSelect(tk.Canvas):
    def __init__(self, master, var, values, cmd=None, w=118, h=30, bg="#161922", fg="#e2e8f0", parent_bg="#0d0f14", border="#1e2433"):
        super().__init__(master, width=w, height=h, bg=parent_bg, highlightthickness=0, bd=0, cursor="hand2")
        self.var, self.vals, self.cmd, self.w, self.h, self.bg, self.fg, self.pbg, self.brd = var, values, cmd, w, h, bg, fg, parent_bg, border
        self.bind("<Button-1>", self._pop); self._draw()
    def _draw(self):
        self.delete("all"); self.img = make_rr(self.w, self.h, self.h//2, self.bg, self.pbg, self.brd, 1)
        self.create_image(0, 0, anchor="nw", image=self.img)
        self.create_text(12, self.h//2, anchor="w", text=self.var.get(), fill=self.fg, font=("Sans", 8, "bold"))
        self.create_text(self.w-12, self.h//2, anchor="e", text="▾", fill="#94a3b8", font=("Sans", 8, "bold"))
    def _pop(self, _):
        m = tk.Menu(self, tearoff=0, bg="#0d0f14", fg="#e2e8f0", activebackground="#00f5d4", activeforeground="#050507", bd=0)
        for v in self.vals: m.add_command(label=v, command=lambda val=v: [self.var.set(val), self._draw(), self.cmd and self.cmd(val)])
        m.tk_popup(self.winfo_rootx(), self.winfo_rooty() + self.h + 4)

class PillButton(tk.Canvas):
    def __init__(self, master, text="", command=None, bg="#1e293b", fg="#ffffff", w=120, h=30, parent_bg="#0d0f14"):
        super().__init__(master, width=w, height=h, bg=parent_bg, highlightthickness=0, bd=0, cursor="hand2")
        self.img = make_rr(w, h, h//2, bg, parent_bg); self.create_image(0, 0, anchor="nw", image=self.img)
        self.create_text(w//2, h//2, text=text, fill=fg, font=("Sans", 8, "bold"))
        if command: self.bind("<Button-1>", lambda e: command())

class SlideSwitch(tk.Canvas):
    def __init__(self, master, initial=False, command=None, on_col="#00f5d4", bg_col="#0d0f14"):
        super().__init__(master, width=50, height=24, bg=bg_col, highlightthickness=0, bd=0, cursor="hand2")
        self.state, self.cmd, self.on_col, self.bg_col = bool(initial), command, on_col, bg_col
        self.pos = 27.0 if self.state else 3.0; self.bind("<Button-1>", self.toggle); self._draw()
    def toggle(self, _=None):
        self.state = not self.state; self._anim(27.0 if self.state else 3.0)
        if self.cmd: self.cmd(self.state)
    def _anim(self, t):
        if abs(self.pos - t) < 1.2: self.pos = t; self._draw(); return
        self.pos += (t - self.pos) * 0.42; self._draw(); self.after(14, lambda: self._anim(t))
    def _draw(self):
        self.delete("all")
        self.create_image(0, 0, anchor="nw", image=make_rr(50, 24, 12, self.on_col if self.state else "#1e293b", self.bg_col))
        self.create_image(int(self.pos), 3, anchor="nw", image=make_rr(18, 18, 9, "#050507" if self.state else "#f8fafc", self.on_col if self.state else "#1e293b"))

class SlideSlider(tk.Canvas):
    def __init__(self, master, lo=2, hi=64, initial=10, command=None, col="#00f5d4", bg_col="#0d0f14"):
        super().__init__(master, width=260, height=26, bg=bg_col, highlightthickness=0, bd=0, cursor="hand2")
        self.lo, self.hi, self.val, self.cmd, self.col, self.bg_col = lo, hi, initial, command, col, bg_col
        self.bind("<Button-1>", self._drag); self.bind("<B1-Motion>", self._drag); self._draw()
    def _drag(self, e):
        pct = max(0.0, min(1.0, (e.x - 13) / 234.0)); self.val = int(round(self.lo + pct * (self.hi - self.lo))); self._draw()
        if self.cmd: self.cmd(self.val)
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

class BedrockForgeV27:
    def __init__(self, r):
        self.r, self.proc, self.xproc, self.players = r, None, None, set()
        pc = load_pcfg()
        self.theme_v = tk.StringVar(value=pc.get("theme", "Cyber Teal"))
        self.lang_v = tk.StringVar(value=pc.get("lang", "EN"))
        self.dc_hook = tk.StringVar(value=os.environ.get("BEDROCKFORGE_DISCORD_WEBHOOK", pc.get("dc_hook", "")))
        self.dc_tok = tk.StringVar(value=pc.get("dc_tok", "")); self.dc_chan = tk.StringVar(value=pc.get("dc_chan", ""))
        self.dc_admins = tk.StringVar(value=pc.get("dc_admins", "")); self.dc_on = pc.get("dc_on", False)
        self.watchdog_on, self.dc_last_id = True, None
        r.title("BedrockForge v27.6"); r.geometry("1140x685")
        self._build_ui(); self.poll_dc(); self.tick_stats()

    def _build_ui(self):
        for w in self.r.winfo_children(): w.destroy()
        BG, SIDE, CARD, ACC, BRD = THEMES.get(self.theme_v.get(), THEMES["Cyber Teal"])
        self.C = (BG, SIDE, CARD, ACC, BRD); self.r.configure(bg=BG)
        self.side = tk.Frame(self.r, bg=SIDE, width=215); self.side.pack(side=tk.LEFT, fill=tk.Y); self.side.pack_propagate(False)
        brand = tk.Frame(self.side, bg=SIDE, pady=14, padx=14); brand.pack(fill=tk.X)
        ip = os.path.join(ROOT_DIR, "icon.png")
        if os.path.exists(ip):
            self.logo_img = tk.PhotoImage(file=ip).subsample(2, 2); self.r.iconphoto(True, tk.PhotoImage(file=ip))
            tk.Label(brand, image=self.logo_img, bg=SIDE).pack(side=tk.LEFT, padx=(0, 8))
        tk.Label(brand, text="BEDROCKFORGE", fg=ACC, bg=SIDE, font=("Sans", 10, "bold")).pack(side=tk.LEFT)
        tk.Label(self.side, text="  v27.6 CLEAN EDITION", fg="#64748b", bg=SIDE, font=("Monospace", 8, "bold")).pack(anchor="w", padx=12, pady=(0, 10))

        self.nav_ind = tk.Canvas(self.side, width=5, height=26, bg=SIDE, highlightthickness=0, bd=0)
        self.nav_ind.ind = make_rr(5, 26, 2, ACC, SIDE); self.nav_ind.create_image(0, 0, anchor="nw", image=self.nav_ind.ind); self.nav_ind.place(x=4, y=74)
        self.nav_btns, self.pages = {}, {}
        icons = ["▸", "◈", "◉", "◈", "▣", "❖", "◎", "⚙"]
        names = LANGS.get(self.lang_v.get(), LANGS["EN"])
        for i, (k, ic, nm) in enumerate(zip(("con","dash","dsc","acc","bak","add","wld","cfg"), icons, names)):
            b = tk.Label(self.side, text=f"  {ic}   {nm}", anchor="w", padx=14, pady=8, bg=SIDE, fg="#cbd5e1", font=("Sans", 9, "bold"), cursor="hand2")
            b.pack(fill=tk.X); b.bind("<Button-1>", lambda e, key=k, y=74+i*34: self.show_page(key, y)); self.nav_btns[k] = b

        main = tk.Frame(self.r, bg=BG); main.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        top = tk.Frame(main, bg=CARD, height=54, padx=14); top.pack(fill=tk.X); top.pack_propagate(False)
        self.st_lbl = tk.Label(top, text="● OFFLINE", fg="#f43f5e", bg=CARD, font=("Sans", 9, "bold")); self.st_lbl.pack(side=tk.LEFT)
        self.srv_var = tk.StringVar(value="default")
        PillSelect(top, self.srv_var, ["default"]+sorted(os.listdir(SERVERS_DIR)), self.switch_srv, w=104, bg=BG, parent_bg=CARD, border=BRD).pack(side=tk.LEFT, padx=6)
        PillSelect(top, self.theme_v, list(THEMES.keys()), lambda _: self.save_ui_pref(), w=136, bg=BG, parent_bg=CARD, border=BRD).pack(side=tk.LEFT, padx=4)
        PillSelect(top, self.lang_v, list(LANGS.keys()), lambda _: self.save_ui_pref(), w=68, bg=BG, parent_bg=CARD, border=BRD).pack(side=tk.LEFT, padx=4)
        self.stat_pill = tk.Label(top, text="0 Online", fg="#94a3b8", bg=BG, padx=9, pady=4, font=("Monospace", 8, "bold")); self.stat_pill.pack(side=tk.LEFT, padx=6)
        PillButton(top, text="Stop", command=lambda: self.send("stop"), bg="#e11d48", w=66, parent_bg=CARD).pack(side=tk.RIGHT, padx=3, pady=12)
        PillButton(top, text="Start", command=self.start_srv, bg="#16a34a", w=72, parent_bg=CARD).pack(side=tk.RIGHT, padx=3, pady=12)
        PillButton(top, text="Xbox", command=self.tog_xbox, bg="#4f46e5", w=66, parent_bg=CARD).pack(side=tk.RIGHT, padx=3, pady=12)
        PillButton(top, text="Web", command=self.open_web, bg="#0284c7", w=64, parent_bg=CARD).pack(side=tk.RIGHT, padx=3, pady=12)
        self.body = tk.Frame(main, bg=BG, padx=14, pady=12); self.body.pack(fill=tk.BOTH, expand=True)
        BG, SIDE, CARD, ACC, BRD = self.C
        # 1. Console
        w, p = make_card(self.body, 885, 595, CARD, BG, BRD); self.pages["con"] = w
        qb = tk.Frame(p, bg=CARD); qb.pack(fill=tk.X, pady=(0, 8))
        for t, c in [("Day","time set day"),("Clear","weather clear"),("Save All","save hold"),("Players","list")]:
            PillButton(qb, text=t, command=lambda x=c: self.send(x), bg="#1e293b", w=84, h=26, parent_bg=CARD).pack(side=tk.LEFT, padx=3)
        self.out = tk.Text(p, bg=BG, fg="#e2e8f0", font=("Monospace", 9), bd=0, padx=12, pady=10); self.out.pack(fill=tk.BOTH, expand=True)
        cb2 = tk.Frame(p, bg=CARD, pady=8); cb2.pack(fill=tk.X)
        self.cmd_box = RoundedEntry(cb2, w=745, h=34, bg=BG, parent_bg=CARD, fg=ACC, border=BRD); self.cmd_box.pack(side=tk.LEFT)
        self.cmd_box.ent.bind("<Return>", lambda e: self.send_cmd()); PillButton(cb2, text="Send ➤", command=self.send_cmd, bg="#0284c7", w=92, h=34, parent_bg=CARD).pack(side=tk.RIGHT)

        # 2. Sliders & Toggles
        w, p = make_card(self.body, 885, 595, CARD, BG, BRD); self.pages["dash"] = w
        tk.Label(p, text="SERVER AUTOMATION & PERFORMANCE", fg=ACC, bg=CARD, font=("Sans", 11, "bold")).pack(anchor="w", pady=(0, 12))
        for lbl, init, fn in [("Auto-Crash Watchdog", True, lambda v: setattr(self,"watchdog_on",v)), ("Discord Live Bridge", self.dc_on, self.tog_dc), ("Allowlist Whitelist", False, lambda v: self.send("allowlist on" if v else "allowlist off")), ("Xbox Live Auth (online-mode)", True, lambda v: self.set_prop("online-mode", str(v).lower())), ("Allow Cheats", True, lambda v: self.set_prop("allow-cheats", str(v).lower()))]:
            rw = tk.Frame(p, bg=CARD); rw.pack(fill=tk.X, pady=7); tk.Label(rw, text=lbl, fg="#e2e8f0", bg=CARD, font=("Sans", 10)).pack(side=tk.LEFT); SlideSwitch(rw, initial=init, command=fn, on_col=ACC, bg_col=CARD).pack(side=tk.RIGHT)
        self.mp_lbl = tk.Label(p, text="Max Players: 10", fg="#cbd5e1", bg=CARD, font=("Sans", 9, "bold")); self.mp_lbl.pack(anchor="w", pady=(14,2))
        SlideSlider(p, 2, 50, 10, command=lambda v: [self.mp_lbl.config(text=f"Max Players: {v}"), self.set_prop("max-players", str(v))], col=ACC, bg_col=CARD).pack(anchor="w")

        # 3. Discord (Curved RoundedEntry Boxes)
        w, p = make_card(self.body, 885, 595, CARD, BG, BRD); self.pages["dsc"] = w
        tk.Label(p, text="DISCORD WEBHOOK & REMOTE !CMD TERMINAL", fg=ACC, bg=CARD, font=("Sans", 11, "bold")).pack(anchor="w", pady=(0, 10))
        for t, v, s in [("Webhook URL:",self.dc_hook,""),("Bot Token (2-way chat):",self.dc_tok,"*"),("Channel ID:",self.dc_chan,""),("Admin Discord User IDs (comma-separated for !cmd):",self.dc_admins,"")]:
            tk.Label(p, text=t, fg="#cbd5e1", bg=CARD, font=("Sans", 9, "bold")).pack(anchor="w", pady=(6,3))
            RoundedEntry(p, textvariable=v, show=s, w=835, h=36, bg=BG, parent_bg=CARD, fg=ACC, border=BRD).pack(anchor="w")
        PillButton(p, text="Save & Send Test", command=self.save_dc, bg="#16a34a", w=160, h=34, parent_bg=CARD).pack(anchor="w", pady=14)

        # 4. Access & Radar (Balanced 2-Column)
        w, p = make_card(self.body, 885, 595, CARD, BG, BRD); self.pages["acc"] = w
        tk.Label(p, text="PLAYER ACCESS & LIVE RADAR", fg=ACC, bg=CARD, font=("Sans", 11, "bold")).pack(anchor="w", pady=(0, 12))
        grid_a = tk.Frame(p, bg=CARD); grid_a.pack(fill=tk.X)
        for i, (t, c, bg) in enumerate([("Whitelist Player", lambda: [n := simpledialog.askstring("Allowlist","Gamertag:"), n and self.send(f"allowlist add \"{n}\"")], "#16a34a"), ("Op Player", lambda: [n := simpledialog.askstring("Op","Gamertag:"), n and self.send(f"op \"{n}\"")], "#0284c7"), ("Scan Coordinates", lambda: self.send("querytarget @a"), "#4f46e5"), ("TP All to Spawn", lambda: self.send("tp @a 0 100 0"), "#d97706")]):
            PillButton(grid_a, text=t, command=c, bg=bg, w=195, h=36, parent_bg=CARD).grid(row=i//2, column=i%2, padx=8, pady=8, sticky="w")

        # 5. Backups (Curved Cards — Zero Boxy Listbox)
        w, p = make_card(self.body, 885, 595, CARD, BG, BRD); self.pages["bak"] = w
        bhdr = tk.Frame(p, bg=CARD); bhdr.pack(fill=tk.X, pady=(0, 12))
        tk.Label(bhdr, text="WORLD SNAPSHOTS & BACKUPS", fg=ACC, bg=CARD, font=("Sans", 11, "bold")).pack(side=tk.LEFT)
        PillButton(bhdr, text="+ Create Backup", command=self.make_bak, bg="#16a34a", w=140, h=32, parent_bg=CARD).pack(side=tk.RIGHT)
        self.bak_wrap = tk.Frame(p, bg=CARD); self.bak_wrap.pack(fill=tk.BOTH, expand=True)
        # 6. Mod Hub (Balanced 2-Column Grid)
        w, p = make_card(self.body, 885, 595, CARD, BG, BRD); self.pages["add"] = w
        PillButton(p, text="Import .mcaddon / .mcpack", command=self.imp_addon, bg="#0284c7", w=210, h=34, parent_bg=CARD).pack(anchor="w", pady=(0,12))
        mgrid = tk.Frame(p, bg=CARD); mgrid.pack(fill=tk.X)
        for i, m in enumerate(["Furniture Pack","VeinMiner","TreeCapitator","Death Graves","Land Claims","Health Bar","1-Player Sleep","Auto-Smelt"]):
            PillButton(mgrid, text=f"Install {m}", command=lambda x=m: self.log(f"[ModHub] {x} ready"), bg="#1e293b", w=260, h=36, parent_bg=CARD).grid(row=i//2, column=i%2, padx=8, pady=6, sticky="w")

        # 7. World & Seed (Full Controls + Curved Seed Input)
        w, p = make_card(self.body, 885, 595, CARD, BG, BRD); self.pages["wld"] = w
        tk.Label(p, text="WORLD SEED, GAMEMODE & DIFFICULTY", fg=ACC, bg=CARD, font=("Sans", 11, "bold")).pack(anchor="w", pady=(0, 10))
        self.seed_v = tk.StringVar(value=self.get_prop("level-seed"))
        RoundedEntry(p, textvariable=self.seed_v, w=520, h=36, bg=BG, parent_bg=CARD, fg=ACC, border=BRD).pack(anchor="w", pady=4)
        PillButton(p, text="Save World Seed", command=lambda: self.set_prop("level-seed", self.seed_v.get().strip()), bg="#16a34a", w=160, h=34, parent_bg=CARD).pack(anchor="w", pady=(4, 14))
        gmrow = tk.Frame(p, bg=CARD); gmrow.pack(anchor="w", pady=4)
        for gm in ("survival", "creative", "adventure"):
            PillButton(gmrow, text=f"Mode: {gm.title()}", command=lambda g=gm: [self.set_prop("gamemode", g), self.send(f"defaultgamemode {g}")], bg="#1e293b", w=145, h=32, parent_bg=CARD).pack(side=tk.LEFT, padx=4)
        dfrow = tk.Frame(p, bg=CARD); dfrow.pack(anchor="w", pady=8)
        for df in ("peaceful", "easy", "normal", "hard"):
            PillButton(dfrow, text=df.title(), command=lambda d=df: [self.set_prop("difficulty", d), self.send(f"difficulty {d}")], bg="#334155", w=110, h=32, parent_bg=CARD).pack(side=tk.LEFT, padx=4)

        # 8. Config (Structured Curved Controls — Zero Boxy Text)
        w, p = make_card(self.body, 885, 595, CARD, BG, BRD); self.pages["cfg"] = w
        tk.Label(p, text="SERVER PROPERTIES & ENGINE SETTINGS", fg=ACC, bg=CARD, font=("Sans", 11, "bold")).pack(anchor="w", pady=(0, 12))
        g = tk.Frame(p, bg=CARD); g.pack(fill=tk.X)
        self.cfg_vars = {}
        for i, (k, lbl) in enumerate([("server-name","Server Name"),("server-port","IPv4 Port"),("tick-distance","Tick Distance (4-12)"),("max-threads","Server Threads")]):
            f = tk.Frame(g, bg=CARD); f.grid(row=i//2, column=i%2, padx=8, pady=6, sticky="w")
            tk.Label(f, text=lbl, fg="#94a3b8", bg=CARD, font=("Sans", 8, "bold")).pack(anchor="w", pady=(0, 3))
            v = tk.StringVar(value=self.get_prop(k)); self.cfg_vars[k] = v
            RoundedEntry(f, textvariable=v, w=395, h=34, bg=BG, parent_bg=CARD, fg=ACC, border=BRD).pack(anchor="w")
        perm_r = tk.Frame(p, bg=CARD); perm_r.pack(fill=tk.X, pady=(12, 6), padx=8)
        tk.Label(perm_r, text="Default Join Permission", fg="#e2e8f0", bg=CARD, font=("Sans", 10)).pack(side=tk.LEFT)
        self.perm_v = tk.StringVar(value=self.get_prop("default-player-permission-level") or "member")
        PillSelect(perm_r, self.perm_v, ["visitor","member","operator"], lambda v: self.set_prop("default-player-permission-level", v), w=130, bg=BG, parent_bg=CARD, border=BRD).pack(side=tk.RIGHT)
        for k, lbl in [("force-gamemode","Force Default Gamemode"),("pvp","Player vs Player (PvP)"),("spawn-monsters","Spawn Hostile Mobs"),("enable-command-block","Enable Command Blocks")]:
            rw = tk.Frame(p, bg=CARD); rw.pack(fill=tk.X, pady=6, padx=8)
            tk.Label(rw, text=lbl, fg="#e2e8f0", bg=CARD, font=("Sans", 10)).pack(side=tk.LEFT)
            SlideSwitch(rw, initial=(self.get_prop(k).lower()=="true"), command=lambda v, key=k: self.set_prop(key, str(v).lower()), on_col=ACC, bg_col=CARD).pack(side=tk.RIGHT)
        PillButton(p, text="Save All Settings", command=self.save_all_cfg, bg="#16a34a", w=165, h=34, parent_bg=CARD).pack(anchor="w", padx=8, pady=(14, 0))
        self.show_page("con", 74)
    def save_ui_pref(self):
        pc = load_pcfg(); pc["theme"] = self.theme_v.get(); pc["lang"] = self.lang_v.get(); save_pcfg(pc); self._build_ui()
    def save_all_cfg(self):
        for k, v in self.cfg_vars.items(): self.set_prop(k, v.get().strip())
        messagebox.showinfo("Saved", "All server.properties settings saved!")
    def show_page(self, key, ty):
        BG, SIDE, CARD, ACC, BRD = self.C
        for p in self.pages.values(): p.pack_forget()
        for k, b in self.nav_btns.items(): b.config(bg=CARD if k==key else SIDE, fg=ACC if k==key else "#cbd5e1")
        if key=="cfg": [v.set(self.get_prop(k)) for k, v in self.cfg_vars.items()]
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
        BG, SIDE, CARD, ACC, BRD = self.C
        for w in self.bak_wrap.winfo_children(): w.destroy()
        bd = os.path.join(DIR, "backups")
        files = sorted(os.listdir(bd), reverse=True)[:8] if os.path.exists(bd) else []
        if not files:
            tk.Label(self.bak_wrap, text="No backups yet — click + Create Backup above.", fg="#64748b", bg=CARD, font=("Sans", 9)).pack(pady=30); return
        for f in files:
            fp = os.path.join(bd, f); b = os.path.getsize(fp); sz = f"{b/1048576:.1f} MB" if b >= 1048576 else f"{max(1, b//1024)} KB"
            row = tk.Canvas(self.bak_wrap, width=835, height=48, bg=CARD, highlightthickness=0, bd=0); row.pack(pady=4)
            row.bg_img = make_rr(835, 48, 12, BG, CARD, BRD, 1); row.create_image(0, 0, anchor="nw", image=row.bg_img)
            row.create_text(16, 24, anchor="w", text=f"{f}   ({sz})", fill="#e2e8f0", font=("Monospace", 9, "bold"))
            rb = PillButton(row, text="Restore", command=lambda x=fp, n=f: self.rest_bak(x, n), bg="#0284c7", w=82, h=28, parent_bg=BG)
            db = PillButton(row, text="Delete", command=lambda x=fp: [os.remove(x), self.ref_bak()], bg="#e11d48", w=74, h=28, parent_bg=BG)
            row.create_window(736, 24, anchor="e", window=rb); row.create_window(818, 24, anchor="e", window=db)

    def rest_bak(self, fp, name):
        if messagebox.askyesno("Restore World", f"Replace current world with {name}?"):
            wd = os.path.join(DIR, "worlds"); shutil.rmtree(wd, ignore_errors=True); os.makedirs(wd, exist_ok=True)
            shutil.unpack_archive(fp, wd); self.log(f"[Backup] Restored {name}")

    def imp_addon(self):
        fp = filedialog.askopenfilename(filetypes=[("Addon","*.mcaddon *.mcpack *.zip")])
        if fp: self.log(f"[Add-On] {os.path.basename(fp)}")
    def tog_xbox(self):
        jar = os.path.expanduser("~/xbox/MCXboxBroadcastStandalone.jar")
        if os.path.exists(jar) and (not self.xproc or self.xproc.poll() is not None): self.xproc = subprocess.Popen(["java","-jar",jar],cwd=os.path.dirname(jar)); self.log("[Xbox] Started")
    def open_web(self): subprocess.Popen(["xdg-open","http://127.0.0.1:8080"],stderr=subprocess.DEVNULL)
    def log(self, m): self.out.insert(tk.END, m+"\n"); self.out.see(tk.END)
    def send_cmd(self): c = self.cmd_box.ent.get().strip(); self.cmd_box.ent.delete(0,tk.END); self.send(c)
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
        if not silent: self.send_dc("BedrockForge v27.6 Connected!", force=True)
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
        self.stat_pill.config(text=f"{len(self.players)} Online"); self.r.after(3000, self.tick_stats)

if __name__ == "__main__":
    root = tk.Tk(className="BedrockForge"); BedrockForgeV27(root); root.mainloop()
