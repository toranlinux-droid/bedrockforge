import gc, os, re, sys, time, random, platform
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json, base64, shutil, zipfile, psutil, urllib.request, subprocess, threading, tkinter as tk
from datetime import datetime
from tkinter import scrolledtext, simpledialog, messagebox, ttk, filedialog

ROOT_DIR = os.path.expanduser("~/mcserver")
SERVERS_DIR = os.path.expanduser("~/bedrockforge_servers")
os.makedirs(SERVERS_DIR, exist_ok=True)
DIR = ROOT_DIR
XDIR = os.path.expanduser("~/xbox")
BDIR = os.path.join(DIR, "backups")
os.makedirs(BDIR, exist_ok=True)

THEMES = {
    "Cyber Teal":   {"bg": "#050507", "card": "#0d0f14", "nav": "#161922", "pri": "#00f5d4", "sec": "#0284c7", "hi": "#00ff87"},
    "Redstone":     {"bg": "#0b0406", "card": "#18080c", "nav": "#260d14", "pri": "#ff4d6d", "sec": "#dc2626", "hi": "#ff8fa3"},
    "Emerald":      {"bg": "#030a07", "card": "#081711", "nav": "#0f291e", "pri": "#34d399", "sec": "#059669", "hi": "#6ee7b7"},
    "Arch Blue":    {"bg": "#040810", "card": "#0a1324", "nav": "#11203b", "pri": "#38bdf8", "sec": "#2563eb", "hi": "#7dd3fc"},
    "Amethyst End": {"bg": "#090410", "card": "#140a24", "nav": "#22113d", "pri": "#c084fc", "sec": "#9333ea", "hi": "#e879f9"},
    "Nether Gold":  {"bg": "#0d0903", "card": "#1c1306", "nav": "#2e200a", "pri": "#fbbf24", "sec": "#d97706", "hi": "#fde047"},
    "Sculk Dark":   {"bg": "#02080a", "card": "#06141a", "nav": "#0b222b", "pri": "#22d3ee", "sec": "#0891b2", "hi": "#67e8f9"},
    "Sunset Blaze": {"bg": "#0f0604", "card": "#210d08", "nav": "#36150d", "pri": "#fb923c", "sec": "#ea580c", "hi": "#fdba74"},
    "Matrix Green": {"bg": "#020802", "card": "#061406", "nav": "#0b240b", "pri": "#4ade80", "sec": "#16a34a", "hi": "#86efac"},
    "Arctic Frost": {"bg": "#06090e", "card": "#0f1724", "nav": "#1a273b", "pri": "#93c5fd", "sec": "#3b82f6", "hi": "#dbeafe"},
}

LANGS = {
    "EN": {"con": "🖥️ Consoles", "bak": "📦 Backups", "acc": "🛡️ Access", "rad": "🗺️ Radar", "dsc": "💬 Discord", "cfg": "⚙️ Config", "add": "🧩 Add-Ons", "wld": "🌍 World", "sch": "⏰ Auto", "cmd": "🎮 Commands",
           "start": "▶ START ALL", "restart": "↻ RESTART", "stop": "■ STOP ALL", "backup": "💾 BACKUP", "upd": "🔄 Update MC", "ann": "📢 Announce", "ip": "📋 Copy IP",
           "m_coords": "📍 Coords ▾", "m_keep": "🎒 KeepInv ▾", "m_time": "☀️ Time ▾", "m_diff": "⚔️ Difficulty ▾", "m_sweep": "🧹 Sweep ▾",
           "send": "🚀 Send", "xb": "🎮 Toggle Xbox", "plain_on": "🗣️ Plain English: ON", "plain_off": "📜 Raw Logs: ON",
           "inst": "🗂️ INSTANCE:", "new": "➕ New", "del": "🗑️ Del", "tun": "🌐 Tunnel", "web_on": "🌐 Web: ON", "web_off": "🌐 Web: OFF"},
    "ES": {"con": "🖥️ Consolas", "bak": "📦 Copias", "acc": "🛡️ Access", "rad": "🗺️ Radar", "dsc": "💬 Discord", "cfg": "⚙️ Config", "add": "🧩 Add-Ons", "wld": "🌍 Mundo", "sch": "⏰ Auto", "cmd": "🎮 Comandos",
           "start": "▶ INICIAR", "restart": "↻ REINICIAR", "stop": "■ DETENER", "backup": "💾 RESPALDO", "upd": "🔄 Actualizar", "ann": "📢 Anunciar", "ip": "📋 Copiar IP",
           "m_coords": "📍 Coords ▾", "m_keep": "🎒 Inventario ▾", "m_time": "☀️ Tiempo ▾", "m_diff": "⚔️ Dificultad ▾", "m_sweep": "🧹 Limpiar ▾",
           "send": "🚀 Enviar", "xb": "🎮 Alternar Xbox", "plain_on": "🗣️ Texto Simple: ON", "plain_off": "📜 Logs Crudos: ON",
           "inst": "🗂️ INSTANCIA:", "new": "➕ Nuevo", "del": "🗑️ Borrar", "tun": "🌐 Túnel", "web_on": "🌐 Web: ON", "web_off": "🌐 Web: OFF"},
    "FR": {"con": "🖥️ Consoles", "bak": "📦 Sauvegardes", "acc": "🛡️ Access", "rad": "🗺️ Radar", "dsc": "💬 Discord", "cfg": "⚙️ Config", "add": "🧩 Add-Ons", "wld": "🌍 Monde", "sch": "⏰ Auto", "cmd": "🎮 Commandes",
           "start": "▶ DÉMARRER", "restart": "↻ REDÉMARRER", "stop": "■ ARRÊTER", "backup": "💾 SAUVEGARDER", "upd": "🔄 Mise à jour", "ann": "📢 Annoncer", "ip": "📋 Copier IP",
           "m_coords": "📍 Coords ▾", "m_keep": "🎒 Inventaire ▾", "m_time": "☀️ Temps ▾", "m_diff": "⚔️ Difficulté ▾", "m_sweep": "🧹 Nettoyer ▾",
           "send": "🚀 Envoyer", "xb": "🎮 Basculer Xbox", "plain_on": "🗣️ Texte Clair: ON", "plain_off": "📜 Logs Bruts: ON",
           "inst": "🗂️ INSTANCE:", "new": "➕ Nouveau", "del": "🗑️ Suppr.", "tun": "🌐 Tunnel", "web_on": "🌐 Web: ON", "web_off": "🌐 Web: OFF"},
    "DE": {"con": "🖥️ Konsolen", "bak": "📦 Backups", "acc": "🛡️ Access", "rad": "🗺️ Radar", "dsc": "💬 Discord", "cfg": "⚙️ Konfig", "add": "🧩 Add-Ons", "wld": "🌍 Welt", "sch": "⏰ Auto", "cmd": "🎮 Befehle",
           "start": "▶ STARTEN", "restart": "↻ NEUSTART", "stop": "■ STOPPEN", "backup": "💾 SICHERN", "upd": "🔄 Update MC", "ann": "📢 Ansage", "ip": "📋 IP Kopieren",
           "m_coords": "📍 Koord. ▾", "m_keep": "🎒 Inventar ▾", "m_time": "☀️ Zeit ▾", "m_diff": "⚔️ Schwierigkeit ▾", "m_sweep": "🧹 Bereinigen ▾",
           "send": "🚀 Senden", "xb": "🎮 Xbox Umschalten", "plain_on": "🗣️ Klartext: AN", "plain_off": "📜 Roh-Logs: AN",
           "inst": "🗂️ INSTANZ:", "new": "➕ Neu", "del": "🗑️ Löschen", "tun": "🌐 Tunnel", "web_on": "🌐 Web: AN", "web_off": "🌐 Web: AUS"},
    "PT": {"con": "🖥️ Consoles", "bak": "📦 Backups", "acc": "🛡️ Access", "rad": "🗺️ Radar", "dsc": "💬 Discord", "cfg": "⚙️ Config", "add": "🧩 Add-Ons", "wld": "🌍 Mundo", "sch": "⏰ Auto", "cmd": "🎮 Comandos",
           "start": "▶ INICIAR", "restart": "↻ REINICIAR", "stop": "■ PARAR", "backup": "💾 BACKUP", "upd": "🔄 Atualizar", "ann": "📢 Anunciar", "ip": "📋 Copiar IP",
           "m_coords": "📍 Coords ▾", "m_keep": "🎒 Inventário ▾", "m_time": "☀️ Tempo ▾", "m_diff": "⚔️ Dificuldade ▾", "m_sweep": "🧹 Limpar ▾",
           "send": "🚀 Enviar", "xb": "🎮 Alternar Xbox", "plain_on": "🗣️ Texto Simples: ON", "plain_off": "📜 Logs Brutos: ON",
           "inst": "🗂️ INSTÂNCIA:", "new": "➕ Novo", "del": "🗑️ Excluir", "tun": "🌐 Túnel", "web_on": "🌐 Web: ON", "web_off": "🌐 Web: OFF"},
    "IT": {"con": "🖥️ Console", "bak": "📦 Backup", "acc": "🛡️ Access", "rad": "🗺️ Radar", "dsc": "💬 Discord", "cfg": "⚙️ Config", "add": "🧩 Add-On", "wld": "🌍 Mondo", "sch": "⏰ Auto", "cmd": "🎮 Comandi",
           "start": "▶ AVVIA", "restart": "↻ RIAVVIA", "stop": "■ FERMA", "backup": "💾 SALVA", "upd": "🔄 Aggiorna", "ann": "📢 Annuncio", "ip": "📋 Copia IP",
           "m_coords": "📍 Coord. ▾", "m_keep": "🎒 Inventario ▾", "m_time": "☀️ Tempo ▾", "m_diff": "⚔️ Difficoltà ▾", "m_sweep": "🧹 Pulisci ▾",
           "send": "🚀 Invia", "xb": "🎮 Xbox On/Off", "plain_on": "🗣️ Testo Chiaro: ON", "plain_off": "📜 Log Grezzi: ON",
           "inst": "🗂️ ISTANZA:", "new": "➕ Nuovo", "del": "🗑️ Elimina", "tun": "🌐 Tunnel", "web_on": "🌐 Web: ON", "web_off": "🌐 Web: OFF"},
    "NL": {"con": "🖥️ Consoles", "bak": "📦 Back-ups", "acc": "🛡️ Access", "rad": "🗺️ Radar", "dsc": "💬 Discord", "cfg": "⚙️ Config", "add": "🧩 Add-ons", "wld": "🌍 Wereld", "sch": "⏰ Auto", "cmd": "🎮 Commando's",
           "start": "▶ STARTEN", "restart": "↻ HERSTART", "stop": "■ STOPPEN", "backup": "💾 BACK-UP", "upd": "🔄 Update MC", "ann": "📢 Bericht", "ip": "📋 Kopieer IP",
           "m_coords": "📍 Coörd. ▾", "m_keep": "🎒 Inventaris ▾", "m_time": "☀️ Tijd ▾", "m_diff": "⚔️ Moeilijkheid ▾", "m_sweep": "🧹 Opruimen ▾",
           "send": "🚀 Stuur", "xb": "🎮 Xbox Wissel", "plain_on": "🗣️ Simpele Tekst: AAN", "plain_off": "📜 Ruwe Logs: AAN",
           "inst": "🗂️ INSTANTIE:", "new": "➕ Nieuw", "del": "🗑️ Wis", "tun": "🌐 Tunnel", "web_on": "🌐 Web: AAN", "web_off": "🌐 Web: UIT"},
    "PL": {"con": "🖥️ Konsole", "bak": "📦 Kopie", "acc": "🛡️ Access", "rad": "🗺️ Radar", "dsc": "💬 Discord", "cfg": "⚙️ Konfig", "add": "🧩 Dodatki", "wld": "🌍 Świat", "sch": "⏰ Auto", "cmd": "🎮 Komendy",
           "start": "▶ START", "restart": "↻ RESTART", "stop": "■ STOP", "backup": "💾 ZAPISZ", "upd": "🔄 Aktualizuj", "ann": "📢 Ogłoszenie", "ip": "📋 Kopiuj IP",
           "m_coords": "📍 Koord. ▾", "m_keep": "🎒 Ekwipunek ▾", "m_time": "☀️ Czas ▾", "m_diff": "⚔️ Poziom ▾", "m_sweep": "🧹 Wyczyść ▾",
           "send": "🚀 Wyślij", "xb": "🎮 Przełącz Xbox", "plain_on": "🗣️ Prosty Tekst: WŁ", "plain_off": "📜 Surowe Logi: WŁ",
           "inst": "🗂️ INSTANCJA:", "new": "➕ Nowy", "del": "🗑️ Usuń", "tun": "🌐 Tunel", "web_on": "🌐 Web: WŁ", "web_off": "🌐 Web: WYŁ"},
    "RU": {"con": "🖥️ Консоль", "bak": "📦 Бэкапы", "acc": "🛡️ Access", "rad": "🗺️ Radar", "dsc": "💬 Discord", "cfg": "⚙️ Настройки", "add": "🧩 Аддоны", "wld": "🌍 Мир", "sch": "⏰ Авто", "cmd": "🎮 Команды",
           "start": "▶ ЗАПУСК", "restart": "↻ РЕСТАРТ", "stop": "■ СТОП", "backup": "💾 БЭКАП", "upd": "🔄 Обновить", "ann": "📢 Объявить", "ip": "📋 Копировать IP",
           "m_coords": "📍 Коорд. ▾", "m_keep": "🎒 Инвентарь ▾", "m_time": "☀️ Время ▾", "m_diff": "⚔️ Сложность ▾", "m_sweep": "🧹 Очистка ▾",
           "send": "🚀 Отправить", "xb": "🎮 Xbox Вкл/Выкл", "plain_on": "🗣️ Простой Текст: ВКЛ", "plain_off": "📜 Сырые Логи: ВКЛ",
           "inst": "🗂️ СЕРВЕР:", "new": "➕ Новый", "del": "🗑️ Удалить", "tun": "🌐 Туннель", "web_on": "🌐 Веб: ВКЛ", "web_off": "🌐 Веб: ВЫКЛ"},
    "TR": {"con": "🖥️ Konsollar", "bak": "📦 Yedekler", "acc": "🛡️ Access", "rad": "🗺️ Radar", "dsc": "💬 Discord", "cfg": "⚙️ Ayarlar", "add": "🧩 Eklentiler", "wld": "🌍 Dünya", "sch": "⏰ Oto", "cmd": "🎮 Komutlar",
           "start": "▶ BAŞLAT", "restart": "↻ YENİDEN", "stop": "■ DURDUR", "backup": "💾 YEDEKLE", "upd": "🔄 Güncelle", "ann": "📢 Duyuru", "ip": "📋 IP Kopyala",
           "m_coords": "📍 Koord. ▾", "m_keep": "🎒 Envanter ▾", "m_time": "☀️ Zaman ▾", "m_diff": "⚔️ Zorluk ▾", "m_sweep": "🧹 Temizle ▾",
           "send": "🚀 Gönder", "xb": "🎮 Xbox Aç/Kapat", "plain_on": "🗣️ Basit Metin: AÇIK", "plain_off": "📜 Ham Kayıtlar: AÇIK",
           "inst": "🗂️ SUNUCU:", "new": "➕ Yeni", "del": "🗑️ Sil", "tun": "🌐 Tünel", "web_on": "🌐 Web: AÇIK", "web_off": "🌐 Web: KAPALI"},
    "JA": {"con": "🖥️ コンソール", "bak": "📦 バックアップ", "acc": "🛡️ Access", "rad": "🗺️ Radar", "dsc": "💬 Discord", "cfg": "⚙️ 設定", "add": "🧩 アドオン", "wld": "🌍 ワールド", "sch": "⏰ 自動", "cmd": "🎮 コマンド",
           "start": "▶ 起動", "restart": "↻ 再起動", "stop": "■ 停止", "backup": "💾 保存", "upd": "🔄 更新", "ann": "📢 通知", "ip": "📋 IPコピー",
           "m_coords": "📍 座標 ▾", "m_keep": "🎒 所持品保持 ▾", "m_time": "☀️ 時間 ▾", "m_diff": "⚔️ 難易度 ▾", "m_sweep": "🧹 掃除 ▾",
           "send": "🚀 送信", "xb": "🎮 Xbox切替", "plain_on": "🗣️ 簡単ログ: ON", "plain_off": "📜 生ログ: ON",
           "inst": "🗂️ サーバー:", "new": "➕ 新規", "del": "🗑️ 削除", "tun": "🌐 トンネル", "web_on": "🌐 Web: ON", "web_off": "🌐 Web: OFF"},
    "KO": {"con": "🖥️ 콘솔", "bak": "📦 백업", "acc": "🛡️ Access", "rad": "🗺️ Radar", "dsc": "💬 Discord", "cfg": "⚙️ 설정", "add": "🧩 애드온", "wld": "🌍 월드", "sch": "⏰ 자동", "cmd": "🎮 명령어",
           "start": "▶ 시작", "restart": "↻ 재시작", "stop": "■ 중지", "backup": "💾 백업", "upd": "🔄 업데이트", "ann": "📢 공지", "ip": "📋 IP 복사",
           "m_coords": "📍 좌표 ▾", "m_keep": "🎒 인벤유지 ▾", "m_time": "☀️ 시간 ▾", "m_diff": "⚔️ 난이도 ▾", "m_sweep": "🧹 청소 ▾",
           "send": "🚀 전송", "xb": "🎮 Xbox 전환", "plain_on": "🗣️ 쉬운 로그: ON", "plain_off": "📜 원본 로그: ON",
           "inst": "🗂️ 인스턴스:", "new": "➕ 새로만들기", "del": "🗑️ 삭제", "tun": "🌐 터널", "web_on": "🌐 웹: ON", "web_off": "🌐 웹: OFF"},
    "ZH": {"con": "🖥️ 控制台", "bak": "📦 备份", "acc": "🛡️ Access", "rad": "🗺️ Radar", "dsc": "💬 Discord", "cfg": "⚙️ 配置", "add": "🧩 附加包", "wld": "🌍 世界", "sch": "⏰ 自动", "cmd": "🎮 指令",
           "start": "▶ 启动", "restart": "↻ 重启", "stop": "■ 停止", "backup": "💾 备份", "upd": "🔄 更新", "ann": "📢 公告", "ip": "📋 复制IP",
           "m_coords": "📍 坐标 ▾", "m_keep": "🎒 死亡不掉落 ▾", "m_time": "☀️ 时间 ▾", "m_diff": "⚔️ 难度 ▾", "m_sweep": "🧹 清理 ▾",
           "send": "🚀 发送", "xb": "🎮 Xbox开关", "plain_on": "🗣️ 简明日志: 开", "plain_off": "📜 原始日志: 开",
           "inst": "🗂️ 实例:", "new": "➕ 新建", "del": "🗑️ 删除", "tun": "🌐 隧道", "web_on": "🌐 网页: 开", "web_off": "🌐 网页: 关"},
    "HI": {"con": "🖥️ कंसोल", "bak": "📦 बैकअप", "acc": "🛡️ Access", "rad": "🗺️ Radar", "dsc": "💬 Discord", "cfg": "⚙️ सेटिंग्स", "add": "🧩 ऐड-ऑन", "wld": "🌍 वर्ल्ड", "sch": "⏰ ऑटो", "cmd": "🎮 कमांड",
           "start": "▶ शुरू करें", "restart": "↻ रीस्टार्ट", "stop": "■ रोकें", "backup": "💾 बैकअप", "upd": "🔄 अपडेट", "ann": "📢 घोषणा", "ip": "📋 IP कॉपी",
           "m_coords": "📍 निर्देशांक ▾", "m_keep": "🎒 इन्वेंटरी ▾", "m_time": "☀️ समय ▾", "m_diff": "⚔️ कठिनाई ▾", "m_sweep": "🧹 सफाई ▾",
           "send": "🚀 भेजें", "xb": "🎮 Xbox टॉगल", "plain_on": "🗣️ सरल लॉग: चालू", "plain_off": "📜 कच्चे लॉग: चालू",
           "inst": "🗂️ सर्वर:", "new": "➕ नया", "del": "🗑️ हटाएं", "tun": "🌐 टनल", "web_on": "🌐 वेब: चालू", "web_off": "🌐 वेब: बंद"},
    "AR": {"con": "🖥️ الكونسول", "bak": "📦 النسخ", "acc": "🛡️ Access", "rad": "🗺️ Radar", "dsc": "💬 Discord", "cfg": "⚙️ الإعدادات", "add": "🧩 الإضافات", "wld": "🌍 العالم", "sch": "⏰ تلقائي", "cmd": "🎮 الأوامر",
           "start": "▶ تشغيل", "restart": "↻ إعادة", "stop": "■ إيقاف", "backup": "💾 حفظ", "upd": "🔄 تحديث", "ann": "📢 إعلان", "ip": "📋 نسخ IP",
           "m_coords": "📍 الإحداثيات ▾", "m_keep": "🎒 الحقيبة ▾", "m_time": "☀️ الوقت ▾", "m_diff": "⚔️ الصعوبة ▾", "m_sweep": "🧹 تنظيف ▾",
           "send": "🚀 إرسال", "xb": "🎮 تبديل Xbox", "plain_on": "🗣️ نص مبسط: مفعل", "plain_off": "📜 سجل خام: مفعل",
           "inst": "🗂️ الخادم:", "new": "➕ جديد", "del": "🗑️ حذف", "tun": "🌐 النفق", "web_on": "🌐 ويب: مفعل", "web_off": "🌐 ويب: مغلق"},
    "SV": {"con": "🖥️ Konsoler", "bak": "📦 Backuper", "acc": "🛡️ Access", "rad": "🗺️ Radar", "dsc": "💬 Discord", "cfg": "⚙️ Konfig", "add": "🧩 Tillägg", "wld": "🌍 Värld", "sch": "⏰ Auto", "cmd": "🎮 Kommandon",
           "start": "▶ STARTA", "restart": "↻ STARTA OM", "stop": "■ STOPPA", "backup": "💾 SPARA", "upd": "🔄 Uppdatera", "ann": "📢 Meddela", "ip": "📋 Kopiera IP",
           "m_coords": "📍 Koord. ▾", "m_keep": "🎒 Inventarie ▾", "m_time": "☀️ Tid ▾", "m_diff": "⚔️ Svårighet ▾", "m_sweep": "🧹 Rensa ▾",
           "send": "🚀 Skicka", "xb": "🎮 Växla Xbox", "plain_on": "🗣️ Enkel Text: PÅ", "plain_off": "📜 Råloggar: PÅ",
           "inst": "🗂️ INSTANS:", "new": "➕ Ny", "del": "🗑️ Ta bort", "tun": "🌐 Tunnel", "web_on": "🌐 Webb: PÅ", "web_off": "🌐 Webb: AV"},
    "NO": {"con": "🖥️ Konsoller", "bak": "📦 Sikkerhet", "acc": "🛡️ Access", "rad": "🗺️ Radar", "dsc": "💬 Discord", "cfg": "⚙️ Konfig", "add": "🧩 Tillegg", "wld": "🌍 Verden", "sch": "⏰ Auto", "cmd": "🎮 Kommandoer",
           "start": "▶ START", "restart": "↻ OMSTART", "stop": "■ STOPP", "backup": "💾 LAGRE", "upd": "🔄 Oppdater", "ann": "📢 Kunngjør", "ip": "📋 Kopier IP",
           "m_coords": "📍 Koord. ▾", "m_keep": "🎒 Inventar ▾", "m_time": "☀️ Tid ▾", "m_diff": "⚔️ Vanskelighet ▾", "m_sweep": "🧹 Rydd ▾",
           "send": "🚀 Send", "xb": "🎮 Bytt Xbox", "plain_on": "🗣️ Enkel Tekst: PÅ", "plain_off": "📜 Rålogger: PÅ",
           "inst": "🗂️ INSTANS:", "new": "➕ Ny", "del": "🗑️ Slett", "tun": "🌐 Tunnel", "web_on": "🌐 Web: PÅ", "web_off": "🌐 Web: AV"},
    "DA": {"con": "🖥️ Konsoller", "bak": "📦 Backups", "acc": "🛡️ Access", "rad": "🗺️ Radar", "dsc": "💬 Discord", "cfg": "⚙️ Konfig", "add": "🧩 Tilføjelser", "wld": "🌍 Verden", "sch": "⏰ Auto", "cmd": "🎮 Kommandoer",
           "start": "▶ START", "restart": "↻ GENSTART", "stop": "■ STOP", "backup": "💾 GEM", "upd": "🔄 Opdater", "ann": "📢 Besked", "ip": "📋 Kopier IP",
           "m_coords": "📍 Koord. ▾", "m_keep": "🎒 Inventar ▾", "m_time": "☀️ Tid ▾", "m_diff": "⚔️ Sværhed ▾", "m_sweep": "🧹 Ryd ▾",
           "send": "🚀 Send", "xb": "🎮 Skift Xbox", "plain_on": "🗣️ Simpel Tekst: TIL", "plain_off": "📜 Rå Logs: TIL",
           "inst": "🗂️ INSTANS:", "new": "➕ Ny", "del": "🗑️ Slet", "tun": "🌐 Tunnel", "web_on": "🌐 Web: TIL", "web_off": "🌐 Web: FRA"},
    "FI": {"con": "🖥️ Konsolit", "bak": "📦 Varmuuskopiot", "acc": "🛡️ Access", "rad": "🗺️ Radar", "dsc": "💬 Discord", "cfg": "⚙️ Asetukset", "add": "🧩 Lisäosat", "wld": "🌍 Maailma", "sch": "⏰ Auto", "cmd": "🎮 Komennot",
           "start": "▶ KÄYNNISTÄ", "restart": "↻ KÄYNN. UUD.", "stop": "■ PYSÄYTÄ", "backup": "💾 TALLENNA", "upd": "🔄 Päivitä", "ann": "📢 Ilmoita", "ip": "📋 Kopioi IP",
           "m_coords": "📍 Koord. ▾", "m_keep": "🎒 Tavaraluettelo ▾", "m_time": "☀️ Aika ▾", "m_diff": "⚔️ Vaikeus ▾", "m_sweep": "🧹 Siivoa ▾",
           "send": "🚀 Lähetä", "xb": "🎮 Xbox Vaihda", "plain_on": "🗣️ Selkokieli: PÄÄLLÄ", "plain_off": "📜 Raakaloki: PÄÄLLÄ",
           "inst": "🗂️ PALVELIN:", "new": "➕ Uusi", "del": "🗑️ Poista", "tun": "🌐 Tunneli", "web_on": "🌐 Web: PÄÄLLÄ", "web_off": "🌐 Web: POIS"},
    "UK": {"con": "🖥️ Консоль", "bak": "📦 Бекапи", "acc": "🛡️ Access", "rad": "🗺️ Radar", "dsc": "💬 Discord", "cfg": "⚙️ Налаштування", "add": "🧩 Аддони", "wld": "🌍 Світ", "sch": "⏰ Авто", "cmd": "🎮 Команди",
           "start": "▶ ЗАПУСК", "restart": "↻ РЕСТАРТ", "stop": "■ СТОП", "backup": "💾 БЕКАП", "upd": "🔄 Оновити", "ann": "📢 Оголосити", "ip": "📋 Копіювати IP",
           "m_coords": "📍 Коорд. ▾", "m_keep": "🎒 Інвентар ▾", "m_time": "☀️ Час ▾", "m_diff": "⚔️ Складність ▾", "m_sweep": "🧹 Очистка ▾",
           "send": "🚀 Надіслати", "xb": "🎮 Xbox Увімк/Вимк", "plain_on": "🗣️ Простий Текст: УВІМК", "plain_off": "📜 Сирі Логи: УВІМК",
           "inst": "🗂️ СЕРВЕР:", "new": "➕ Новий", "del": "🗑️ Видалити", "tun": "🌐 Тунель", "web_on": "🌐 Веб: УВІМК", "web_off": "🌐 Веб: ВИМК"},
    "VI": {"con": "🖥️ Bảng điều khiển", "bak": "📦 Sao lưu", "acc": "🛡️ Access", "rad": "🗺️ Radar", "dsc": "💬 Discord", "cfg": "⚙️ Cấu hình", "add": "🧩 Tiện ích", "wld": "🌍 Thế giới", "sch": "⏰ Tự động", "cmd": "🎮 Lệnh",
           "start": "▶ KHỞI ĐỘNG", "restart": "↻ KHỞI ĐỘNG LẠI", "stop": "■ DỪNG", "backup": "💾 SAO LƯU", "upd": "🔄 Cập nhật", "ann": "📢 Thông báo", "ip": "📋 Sao chép IP",
           "m_coords": "📍 Tọa độ ▾", "m_keep": "🎒 Giữ đồ ▾", "m_time": "☀️ Thời gian ▾", "m_diff": "⚔️ Độ khó ▾", "m_sweep": "🧹 Dọn dẹp ▾",
           "send": "🚀 Gửi", "xb": "🎮 Bật/Tắt Xbox", "plain_on": "🗣️ Văn bản dễ hiểu: BẬT", "plain_off": "📜 Nhật ký thô: BẬT",
           "inst": "🗂️ MÁY CHỦ:", "new": "➕ Mới", "del": "🗑️ Xóa", "tun": "🌐 Đường hầm", "web_on": "🌐 Web: BẬT", "web_off": "🌐 Web: TẮT"},
    "ID": {"con": "🖥️ Konsol", "bak": "📦 Cadangan", "acc": "🛡️ Access", "rad": "🗺️ Radar", "dsc": "💬 Discord", "cfg": "⚙️ Konfig", "add": "🧩 Add-On", "wld": "🌍 Dunia", "sch": "⏰ Auto", "cmd": "🎮 Perintah",
           "start": "▶ MULAI", "restart": "↻ MULAI ULANG", "stop": "■ BERHENTI", "backup": "💾 CADANGKAN", "upd": "🔄 Perbarui", "ann": "📢 Umumkan", "ip": "📋 Salin IP",
           "m_coords": "📍 Koord. ▾", "m_keep": "🎒 Simpan Barang ▾", "m_time": "☀️ Waktu ▾", "m_diff": "⚔️ Kesulitan ▾", "m_sweep": "🧹 Bersihkan ▾",
           "send": "🚀 Kirim", "xb": "🎮 Ganti Xbox", "plain_on": "🗣️ Teks Sederhana: ON", "plain_off": "📜 Log Mentah: ON",
           "inst": "🗂️ INSTANSI:", "new": "➕ Baru", "del": "🗑️ Hapus", "tun": "🌐 Terowongan", "web_on": "🌐 Web: ON", "web_off": "🌐 Web: OFF"},
    "TH": {"con": "🖥️ คอนโซล", "bak": "📦 สำรองข้อมูล", "acc": "🛡️ Access", "rad": "🗺️ Radar", "dsc": "💬 Discord", "cfg": "⚙️ ตั้งค่า", "add": "🧩 ส่วนเสริม", "wld": "🌍 โลก", "sch": "⏰ อัตโนมัติ", "cmd": "🎮 คำสั่ง",
           "start": "▶ เริ่มทำงาน", "restart": "↻ รีสตาร์ท", "stop": "■ หยุด", "backup": "💾 สำรอง", "upd": "🔄 อัปเดต", "ann": "📢 ประกาศ", "ip": "📋 คัดลอก IP",
           "m_coords": "📍 พิกัด ▾", "m_keep": "🎒 เก็บของ ▾", "m_time": "☀️ เวลา ▾", "m_diff": "⚔️ ความยาก ▾", "m_sweep": "🧹 ล้าง ▾",
           "send": "🚀 ส่ง", "xb": "🎮 สลับ Xbox", "plain_on": "🗣️ ข้อความง่าย: เปิด", "plain_off": "📜 บันทึกดิบ: เปิด",
           "inst": "🗂️ เซิร์ฟเวอร์:", "new": "➕ ใหม่", "del": "🗑️ ลบ", "tun": "🌐 ทันเนล", "web_on": "🌐 เว็บ: เปิด", "web_off": "🌐 เว็บ: ปิด"},
    "EL": {"con": "🖥️ Κονσόλες", "bak": "📦 Αντίγραφα", "acc": "🛡️ Access", "rad": "🗺️ Radar", "dsc": "💬 Discord", "cfg": "⚙️ Ρυθμίσεις", "add": "🧩 Πρόσθετα", "wld": "🌍 Κόσμος", "sch": "⏰ Αυτόματο", "cmd": "🎮 Εντολές",
           "start": "▶ ΕΝΑΡΞΗ", "restart": "↻ ΕΠΑΝΕΚΚΙΝΗΣΗ", "stop": "■ ΔΙΑΚΟΠΗ", "backup": "💾 ΑΠΟΘΗΚΕΥΣΗ", "upd": "🔄 Ενημέρωση", "ann": "📢 Ανακοίνωση", "ip": "📋 Αντιγραφή IP",
           "m_coords": "📍 Συντετ. ▾", "m_keep": "🎒 Αποθέματα ▾", "m_time": "☀️ Ώρα ▾", "m_diff": "⚔️ Δυσκολία ▾", "m_sweep": "🧹 Καθαρισμός ▾",
           "send": "🚀 Αποστολή", "xb": "🎮 Εναλλαγή Xbox", "plain_on": "🗣️ Απλό Κείμενο: ΝΑΙ", "plain_off": "📜 Ακατέργαστα Logs: ΝΑΙ",
           "inst": "🗂️ ΔΙΑΚΟΜΙΣΤΗΣ:", "new": "➕ Νέο", "del": "🗑️ Διαγραφή", "tun": "🌐 Τούνελ", "web_on": "🌐 Web: ΝΑΙ", "web_off": "🌐 Web: ΟΧΙ"},
}

def make_box(parent, height=10, font=("Monospace", 9), padx=14, pady=12, state=tk.NORMAL):
    wrap = tk.Frame(parent, bg="#030305", highlightbackground="#1e293b", highlightthickness=1)
    sb = ttk.Scrollbar(wrap, orient="vertical", style="Slim.Vertical.TScrollbar")
    t = tk.Text(wrap, bg="#030305", fg="#e2e8f0", insertbackground="white", font=font, padx=padx, pady=pady, bd=0, highlightthickness=0, height=height, yscrollcommand=sb.set)
    sb.config(command=t.yview)
    sb.pack(side=tk.RIGHT, fill=tk.Y)
    t.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
    t.config(state=state)
    t._wrap = wrap
    return t

class PillButton(tk.Canvas):
    def __init__(self, parent, text, command, bg="#161922", fg="white", radius=16, padx=14, pady=7, font=("Sans", 9, "bold")):
        self.cmd, self.bg_col, self.fg_col, self.rad, self.padx, self.pady, self.font = command, bg, fg, radius, padx, pady, font
        self.raw_text = text
        pbg = parent.cget("bg") if "bg" in parent.keys() else "#050507"
        super().__init__(parent, width=40, height=28, bg=pbg, highlightthickness=0, cursor="hand2")
        self.txt_id = self.create_text(20, 14, text=text, fill=fg, font=font)
        self.set_text(text)
        self.bind("<Button-1>", lambda e: self.cmd() if self.cmd else None)
        self.bind("<Enter>", lambda e: self._draw(self._lighten(self.bg_col)))
        self.bind("<Leave>", lambda e: self._draw(self.bg_col))

    def set_text(self, text):
        self.raw_text = text
        tmp = tk.Label(self.master, text=text, font=self.font)
        w, h = tmp.winfo_reqwidth() + self.padx * 2, tmp.winfo_reqheight() + self.pady * 2
        tmp.destroy()
        self.config(width=w, height=h)
        self.coords(self.txt_id, w // 2, h // 2)
        self.itemconfig(self.txt_id, text=text)
        self._draw(self.bg_col)

    def set_bg(self, col):
        self.bg_col = col
        self._draw(col)

    def _lighten(self, hx):
        c = [min(255, int(hx[i:i+2], 16) + 22) for i in (1, 3, 5)]
        return f"#{c[0]:02x}{c[1]:02x}{c[2]:02x}"

    def _draw(self, col):
        self.delete("pill")
        w, h, r = int(self["width"]), int(self["height"]), self.rad
        pts = [r,0, w-r,0, w,0, w,r, w,h-r, w,h, w-r,h, r,h, 0,h, 0,h-r, 0,r, 0,0]
        self.create_polygon(pts, smooth=True, fill=col, tags="pill")
        self.tag_lower("pill")


def load_pcfg():
    try: return json.load(open(os.path.join(ROOT_DIR, "panel_config.json")))
    except Exception: return {}
def save_pcfg(d):
    try: json.dump(d, open(os.path.join(ROOT_DIR, "panel_config.json"), "w"), indent=2)
    except Exception: pass
class UltimatePanel:
    def __init__(self, r):
        self.r, self.p, self.xp, self.t0, self.players = r, None, None, None, set()
        self.last_bak = self.last_rst = self.last_tip = self.last_ram_guard = 0
        self.lang = tk.StringVar(value="EN"); self.cur_tab = "con"
        self.srv_var = tk.StringVar(value="default")
        self.httpd = None; self.web_pin = None; self.log_buf = []
        self.plain_mode = True
        r.title("BedrockForge v13.0 // Universal Cross-Platform Edition")
        r.geometry("1220x760")
        r.configure(bg="#050507")

        st = ttk.Style(); st.theme_use("clam")
        for n, c in [("G", "#00ff87"), ("B", "#00f5d4"), ("P", "#a855f7")]:
            st.configure(f"{n}.Horizontal.TProgressbar", troughcolor="#161922", background=c)

        top = tk.Frame(r, bg="#0d0f14", padx=18, pady=10); top.pack(fill=tk.X)
        icon_path = os.path.join(ROOT_DIR, "icon.png")
        if os.path.exists(icon_path):
            self.logo_img = tk.PhotoImage(file=icon_path).subsample(2, 2)
            r.iconphoto(True, tk.PhotoImage(file=icon_path))
            tk.Label(top, image=self.logo_img, bg="#0d0f14").pack(side=tk.LEFT, padx=(0, 8))
        self.logo_lbl = tk.Label(top, text="BEDROCKFORGE", fg="#00f5d4", bg="#0d0f14", font=("Sans", 13, "bold")); self.logo_lbl.pack(side=tk.LEFT)
        self.ver_lbl = tk.Label(top, text="v24.1", fg="#94a3b8", bg="#161922", padx=7, pady=3, font=("Monospace", 8, "bold"))
        self.ver_lbl.pack(side=tk.LEFT, padx=(6, 0))
        PillButton(top, text="🧩 Add Mods", command=self.open_mod_hub, bg="#9333ea", padx=10, pady=4, font=("Sans", 8, "bold")).pack(side=tk.LEFT, padx=(8, 0))
        self.pill = tk.Label(top, text="● OFFLINE", fg="#ff2a6d", bg="#161922", padx=12, pady=5, font=("Sans", 9, "bold")); self.pill.pack(side=tk.LEFT, padx=(12, 6))
        os_tag = "🪟 WINDOWS" if os.name == "nt" else ("🐧 ARCH" if os.path.exists("/etc/arch-release") else f"🐧 {platform.system().upper()}")
        tk.Label(top, text=os_tag, fg="#00f5d4", bg="#161922", padx=10, pady=5, font=("Sans", 8, "bold")).pack(side=tk.LEFT, padx=(0, 6))
        self.tpill = tk.Label(top, text="🌐 TUNNEL: ...", fg="#facc15", bg="#161922", padx=10, pady=5, font=("Sans", 8, "bold")); self.tpill.pack(side=tk.LEFT)

        om = tk.OptionMenu(top, self.lang, *LANGS.keys(), command=lambda _: self.apply_lang())
        om.config(bg="#161922", fg="#00f5d4", highlightthickness=0, bd=0, font=("Sans", 9, "bold")); om.pack(side=tk.RIGHT, padx=(6, 0))
        self.theme_var = tk.StringVar(value="Cyber Teal")
        tm = tk.OptionMenu(top, self.theme_var, *THEMES.keys(), command=lambda _: self.apply_theme())
        tm.config(bg="#161922", fg="#00f5d4", highlightthickness=0, bd=0, font=("Sans", 9, "bold")); tm.pack(side=tk.RIGHT)

        sub = tk.Frame(r, bg="#090b10", padx=18, pady=6); sub.pack(fill=tk.X)
        self.l_inst = tk.Label(sub, text="🗂️ INSTANCE:", fg="#94a3b8", bg="#090b10", font=("Sans", 8, "bold")); self.l_inst.pack(side=tk.LEFT, padx=(0, 6))
        self.srv_menu = tk.OptionMenu(sub, self.srv_var, *self.list_servers(), command=self.switch_server)
        self.srv_menu.config(bg="#161922", fg="#00ff87", highlightthickness=0, bd=0, font=("Sans", 8, "bold")); self.srv_menu.pack(side=tk.LEFT, padx=(0, 6))
        self.b_new = PillButton(sub, text="➕ New", command=self.new_server, bg="#16a34a", padx=10, pady=4, font=("Sans", 8, "bold")); self.b_new.pack(side=tk.LEFT, padx=(0, 4))
        self.b_del = PillButton(sub, text="🗑️ Del", command=self.del_server, bg="#991b1b", padx=9, pady=4, font=("Sans", 8, "bold")); self.b_del.pack(side=tk.LEFT)

        self.top_btns = {}
        for k, c, fn in [("upd", "#0284c7", self.update_mc), ("ann", "#db2777", self.announce), ("ip", "#0d9488", self.copy_ip)]:
            b = PillButton(sub, text=LANGS["EN"][k], command=fn, bg=c, padx=11, pady=5, font=("Sans", 8, "bold"))
            b.pack(side=tk.RIGHT, padx=(4, 0)); self.top_btns[k] = b
        self.b_tun = PillButton(sub, text="🌐 Tunnel", command=self.fix_tunnel, bg="#334155", padx=11, pady=5, font=("Sans", 8, "bold")); self.b_tun.pack(side=tk.RIGHT, padx=(4, 0))
        self.b_web = PillButton(sub, text="🌐 Web: OFF", command=self.toggle_web, bg="#334155", padx=11, pady=5, font=("Sans", 8, "bold"))
        self.b_web.pack(side=tk.RIGHT, padx=(4, 0))

        nav = tk.Frame(r, bg="#161922", padx=16, pady=4); nav.pack(fill=tk.X)
        self.tabs = {}
        for k in ("con", "bak", "acc", "rad", "dsc", "cfg", "add", "wld", "sch", "cmd"):
            b = PillButton(nav, text=LANGS["EN"][k], command=lambda x=k: self.show_tab(x), bg="#161922", fg="#e2e8f0", padx=14, pady=7)
            b.pack(side=tk.LEFT, padx=2); self.tabs[k] = b

        deck = tk.Frame(r, bg="#050507", padx=18, pady=9); deck.pack(fill=tk.X)
        self.pwr_btns = {}
        for k, c, fn in [("start", "#16a34a", self.start_all), ("restart", "#d97706", self.restart), ("stop", "#ff2a6d", self.stop_all), ("backup", "#9b5de5", self.backup)]:
            b = PillButton(deck, text=LANGS["EN"][k], command=fn, bg=c, padx=12, pady=7)
            b.pack(side=tk.LEFT, padx=(0, 5)); self.pwr_btns[k] = b

        self.menus = {
            "📍 Coords ▾": [("✅ Show Coords (ON)", "gamerule showcoordinates true"), ("❌ Hide Coords (OFF)", "gamerule showcoordinates false")],
            "🎒 KeepInv ▾": [("✅ Keep Inventory (ON)", "gamerule keepinventory true"), ("❌ Keep Inventory (OFF)", "gamerule keepinventory false")],
            "☀️ Time ▾": [("🌅 Day + Clear", "time set day"), ("☀️ Noon", "time set noon"), ("🌇 Sunset", "time set sunset"), ("🌙 Midnight", "time set midnight"), ("🌤️ Clear Weather", "weather clear"), ("🌧️ Rain", "weather rain"), ("⛈️ Thunder", "weather thunder")],
            "⚔️ Difficulty ▾": [("🕊️ Peaceful", "difficulty peaceful"), ("😊 Easy", "difficulty easy"), ("🛡️ Normal", "difficulty normal"), ("💀 Hard", "difficulty hard")],
            "🧹 Sweep ▾": [("🗑️ Clear Ground Items", "kill @e[type=item]"), ("🧟 Clear Hostile Mobs", "kill @e[family=monster]"), ("✨ Clear XP Orbs", "kill @e[type=xp_orb]")],
        }
        self.menu_btns = {}
        for mkey, title in reversed(list(zip(("m_coords", "m_keep", "m_time", "m_diff", "m_sweep"), self.menus))):
            b = PillButton(deck, text=title, command=None, bg="#161922", padx=11, pady=7)
            b.cmd = lambda w=b, k=title: self.open_menu(w, k)
            b.pack(side=tk.RIGHT, padx=(4, 0)); self.menu_btns[mkey] = b
        body = tk.Frame(r, bg="#050507", padx=18); body.pack(fill=tk.BOTH, expand=True, pady=(0, 12))
        self.left = tk.Frame(body, bg="#050507"); self.left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 14))
        self.right = tk.Frame(body, bg="#050507", width=290); self.right.pack(side=tk.RIGHT, fill=tk.Y); self.right.pack_propagate(False)

        self.f_con = tk.Frame(self.left, bg="#050507")
        self.con = scrolledtext.ScrolledText(self.f_con, bg="#030305", fg="#e2e8f0", font=("Monospace", 9), padx=12, pady=10, state=tk.DISABLED, height=15)
        self.con.pack(fill=tk.BOTH, expand=True)
        cbot = tk.Frame(self.f_con, bg="#161922", padx=10, pady=6); cbot.pack(fill=tk.X, pady=(0, 8))
        tk.Label(cbot, text="❯", fg="#00f5d4", bg="#161922", font=("Monospace", 10, "bold")).pack(side=tk.LEFT, padx=(2, 6))
        self.ent = tk.Entry(cbot, bg="#161922", fg="white", insertbackground="white", font=("Monospace", 10), bd=0)
        self.ent.pack(side=tk.LEFT, fill=tk.X, expand=True); self.ent.bind("<Return>", lambda e: self.send_ent())
        self.b_send = PillButton(cbot, text="🚀 Send", command=self.send_ent, bg="#0284c7", padx=12, pady=5); self.b_send.pack(side=tk.RIGHT)

        xhdr = tk.Frame(self.f_con, bg="#161922"); xhdr.pack(fill=tk.X)
        tk.Label(xhdr, text="🎮 XBOX FRIENDS BROADCAST LOG", fg="#4ade80", bg="#161922", padx=12, pady=5, font=("Sans", 9, "bold")).pack(side=tk.LEFT)
        self.b_xb = PillButton(xhdr, text="🎮 Toggle Xbox", command=self.toggle_xb, bg="#334155", padx=10, pady=3, font=("Sans", 8, "bold")); self.b_xb.pack(side=tk.RIGHT, padx=8, pady=4)
        self.b_plain = PillButton(xhdr, text="🗣️ Plain English: ON", command=self.toggle_plain, bg="#0d9488", padx=10, pady=3, font=("Sans", 8, "bold"))
        self.b_plain.pack(side=tk.RIGHT, padx=4, pady=4)
        self.xcon = scrolledtext.ScrolledText(self.f_con, bg="#030305", fg="#4ade80", font=("Monospace", 8), padx=12, pady=8, state=tk.DISABLED, height=6)
        self.xcon.pack(fill=tk.X)
        for w in (self.con, self.xcon):
            for tag, col in [("info", "#94a3b8"), ("warn", "#facc15"), ("err", "#ff2a6d"), ("join", "#4ade80"), ("cmd", "#00f5d4")]:
                w.tag_config(tag, foreground=col)

        self.f_bak = tk.Frame(self.left, bg="#0d0f14", padx=16, pady=14)
        tk.Label(self.f_bak, text="📦 WORLD BACKUP & RESTORE", fg="#00f5d4", bg="#0d0f14", font=("Sans", 11, "bold")).pack(anchor="w", pady=(0, 8))
        self.blist = tk.Listbox(self.f_bak, bg="#030305", fg="#e2e8f0", font=("Monospace", 10), highlightthickness=0)
        self.blist.pack(fill=tk.BOTH, expand=True, pady=(0, 10))
        bb = tk.Frame(self.f_bak, bg="#0d0f14"); bb.pack(fill=tk.X)
        PillButton(bb, text="💾 Create Backup", command=self.backup, bg="#9b5de5").pack(side=tk.LEFT, padx=(0, 8))
        PillButton(bb, text="⏪ Restore Selected", command=self.restore_bak, bg="#d97706").pack(side=tk.LEFT, padx=(0, 8))
        PillButton(bb, text="🗑️ Delete", command=self.del_bak, bg="#ff2a6d").pack(side=tk.RIGHT)

        pc_dc = load_pcfg()
        self.dc_hook = tk.StringVar(value=os.environ.get("BEDROCKFORGE_DISCORD_WEBHOOK", pc_dc.get("dc_hook", "")))
        self.dc_tok = tk.StringVar(value=pc_dc.get("dc_tok", ""))
        self.dc_chan = tk.StringVar(value=pc_dc.get("dc_chan", ""))
        self.dc_admins = tk.StringVar(value=pc_dc.get("dc_admins", ""))
        self.dc_on = pc_dc.get("dc_on", False)
        self.dc_last_id = None
        self.f_acc = tk.Frame(self.left, bg="#050507")
        ac = tk.Frame(self.f_acc, bg="#0d0f14", padx=16, pady=14); ac.pack(fill=tk.BOTH, expand=True)
        tk.Label(ac, text="🛡️ ALLOWLIST & PERMISSIONS", fg="#00f5d4", bg="#0d0f14", font=("Sans", 10, "bold")).pack(anchor="w", pady=(0, 8))
        PillButton(ac, text="➕ Whitelist Player", command=lambda: [n := simpledialog.askstring("Allowlist", "Gamertag:"), n and self.send(f"allowlist add \"{n}\"")][0], bg="#16a34a", padx=12, pady=6).pack(anchor="w", pady=4)
        PillButton(ac, text="🔓 Allowlist OFF", command=lambda: self.send("allowlist off"), bg="#334155", padx=12, pady=6).pack(anchor="w", pady=4)

        self.f_rad = tk.Frame(self.left, bg="#050507")
        rd = tk.Frame(self.f_rad, bg="#0d0f14", padx=16, pady=14); rd.pack(fill=tk.BOTH, expand=True)
        tk.Label(rd, text="🗺️ PLAYER RADAR & TELEPORTS", fg="#00f5d4", bg="#0d0f14", font=("Sans", 10, "bold")).pack(anchor="w", pady=(0, 8))
        PillButton(rd, text="🔄 Scan Player Positions", command=lambda: self.send("querytarget @a"), bg="#0284c7", padx=12, pady=6).pack(anchor="w", pady=4)
        PillButton(rd, text="🏠 TP All to Spawn", command=lambda: self.send("tp @a 0 100 0"), bg="#d97706", padx=12, pady=6).pack(anchor="w", pady=4)

        self.f_dsc = tk.Frame(self.left, bg="#050507")
        dc = tk.Frame(self.f_dsc, bg="#0d0f14", padx=18, pady=14); dc.pack(fill=tk.BOTH, expand=True)
        self.b_dc_tog = PillButton(dc, text="🔴 Bridge: OFF", command=self.toggle_dc, bg="#334155", padx=12, pady=6); self.b_dc_tog.pack(anchor="e")
        for t, v, s in [("Webhook URL:", self.dc_hook, ""), ("Bot Token:", self.dc_tok, "*"), ("Channel ID:", self.dc_chan, ""), ("Admin User IDs (!cmd):", self.dc_admins, "")]:
            tk.Label(dc, text=t, fg="#cbd5e1", bg="#0d0f14", font=("Sans", 9, "bold")).pack(anchor="w", pady=(6, 2))
            tk.Entry(dc, textvariable=v, show=s, bg="#030305", fg="#00f5d4", insertbackground="white").pack(fill=tk.X, ipady=5)
        PillButton(dc, text="💾 Save & Test", command=self.save_dc_cfg, bg="#16a34a", padx=14, pady=7).pack(anchor="w", pady=10)

        self.f_cfg = tk.Frame(self.left, bg="#0d0f14", padx=16, pady=14)
        tk.Label(self.f_cfg, text="⚙️ SERVER.PROPERTIES & SECURITY", fg="#00f5d4", bg="#0d0f14", font=("Sans", 11, "bold")).pack(anchor="w", pady=(0, 8))
        self.cfg_txt = make_box(self.f_cfg, height=18, font=("Monospace", 10))
        self.cfg_txt._wrap.pack(fill=tk.BOTH, expand=True, pady=(0, 10))
        cb = tk.Frame(self.f_cfg, bg="#0d0f14"); cb.pack(fill=tk.X)
        PillButton(cb, text="💾 Save & Restart", command=self.save_cfg, bg="#16a34a").pack(side=tk.LEFT, padx=(0, 8))
        PillButton(cb, text="➕ Allowlist Player", command=self.add_allow, bg="#0284c7").pack(side=tk.LEFT)

        self.f_add = tk.Frame(self.left, bg="#0d0f14", padx=16, pady=14)
        tk.Label(self.f_add, text="🧩 ADD-ONS & BEHAVIOR PACKS", fg="#00f5d4", bg="#0d0f14", font=("Sans", 11, "bold")).pack(anchor="w", pady=(0, 8))
        self.alist = tk.Listbox(self.f_add, bg="#030305", fg="#4ade80", font=("Monospace", 10), highlightthickness=0)
        self.alist.pack(fill=tk.BOTH, expand=True, pady=(0, 10))
        PillButton(self.f_add, text="📂 Install .mcpack / .zip", command=self.install_addon, bg="#0284c7").pack(anchor="w")

        self.f_wld = tk.Frame(self.left, bg="#0d0f14", padx=16, pady=14)
        tk.Label(self.f_wld, text="🌍 WORLD & SEED GENERATOR", fg="#00f5d4", bg="#0d0f14", font=("Sans", 11, "bold")).pack(anchor="w", pady=(0, 12))
        self.w_name = tk.Entry(self.f_wld, bg="#030305", fg="white", font=("Monospace", 10)); self.w_name.insert(0, "da server")
        self.w_seed = tk.Entry(self.f_wld, bg="#030305", fg="white", font=("Monospace", 10))
        for lbl, ent in [("Level Name:", self.w_name), ("Custom Seed (optional):", self.w_seed)]:
            tk.Label(self.f_wld, text=lbl, fg="#94a3b8", bg="#0d0f14").pack(anchor="w"); ent.pack(fill=tk.X, pady=(2, 10))
        PillButton(self.f_wld, text="🌱 Apply & Generate World", command=self.apply_world, bg="#16a34a").pack(anchor="w")

        self.f_sch = tk.Frame(self.left, bg="#0d0f14", padx=16, pady=14)
        tk.Label(self.f_sch, text="⏰ AUTOMATION & SCHEDULED TASKS", fg="#00f5d4", bg="#0d0f14", font=("Sans", 11, "bold")).pack(anchor="w", pady=(0, 12))
        self.v_bak = tk.BooleanVar(value=True); self.v_rst = tk.BooleanVar(value=False); self.v_tip = tk.BooleanVar(value=True); self.v_ram = tk.BooleanVar(value=True)
        for var, txt in [(self.v_bak, "💾 Auto-Backup World every 30 minutes"), (self.v_rst, "🔄 Auto-Restart Server every 6 hours"), (self.v_tip, "💬 Broadcast Server Tip every 15 minutes"), (self.v_ram, "🛡️ Smart Crostini RAM Guard (clear ground items at >85% RAM)")]:
            tk.Checkbutton(self.f_sch, text=txt, variable=var, bg="#0d0f14", fg="#e2e8f0", selectcolor="#161922", activebackground="#0d0f14", font=("Sans", 10)).pack(anchor="w", pady=6)

        self.f_cmd = tk.Frame(self.left, bg="#0d0f14", padx=16, pady=14)
        tk.Label(self.f_cmd, text="🎮 IN-GAME DONUT SLASH COMMANDS", fg="#00f5d4", bg="#0d0f14", font=("Sans", 11, "bold")).pack(anchor="w", pady=(0, 8))
        ct = scrolledtext.ScrolledText(self.f_cmd, bg="#030305", fg="#e2e8f0", font=("Monospace", 10), padx=12, pady=10)
        ct.pack(fill=tk.BOTH, expand=True)
        ct.insert("1.0", "TELEPORT: /rtp, /spawn, /setspawn, /sethome, /home, /delhome, /teamhome, /setteamhome, /tpa, /tpahere, /tpaccept, /tpdeny\n\nECONOMY:  /bal, /pay, /shop, /sell, /ah, /orders\n\nUTILITY:  /block, /unblock, /afk, /stats, /leaderboard, /ping, /rules, /whereami, /suicide, /donuthelp")
        ct.config(state=tk.DISABLED)

        tel = tk.Frame(self.right, bg="#0d0f14", padx=14, pady=12); tel.pack(fill=tk.X, pady=(0, 10))
        tk.Label(tel, text="📊 SYSTEM TELEMETRY", fg="#00f5d4", bg="#0d0f14", font=("Sans", 9, "bold")).pack(anchor="w", pady=(0, 6))
        self.l_cpu = tk.Label(tel, text="CPU: 0%", fg="#e2e8f0", bg="#0d0f14", font=("Sans", 8, "bold")); self.l_cpu.pack(anchor="w")
        self.b_cpu = ttk.Progressbar(tel, style="G.Horizontal.TProgressbar"); self.b_cpu.pack(fill=tk.X, pady=(2, 6))
        self.l_ram = tk.Label(tel, text="RAM: 0%", fg="#e2e8f0", bg="#0d0f14", font=("Sans", 8, "bold")); self.l_ram.pack(anchor="w")
        self.b_ram = ttk.Progressbar(tel, style="B.Horizontal.TProgressbar"); self.b_ram.pack(fill=tk.X, pady=(2, 6))
        self.l_up = tk.Label(tel, text="UPTIME: 00:00:00", fg="#94a3b8", bg="#0d0f14", font=("Monospace", 8, "bold")); self.l_up.pack(anchor="w")

        pl = tk.Frame(self.right, bg="#0d0f14", padx=14, pady=12); pl.pack(fill=tk.BOTH, expand=True)
        self.l_pl = tk.Label(pl, text="👥 PLAYERS (0)", fg="#00f5d4", bg="#0d0f14", font=("Sans", 9, "bold")); self.l_pl.pack(anchor="w")
        self.plist = tk.Listbox(pl, bg="#030305", fg="#4ade80", highlightthickness=0, font=("Sans", 10, "bold")); self.plist.pack(fill=tk.BOTH, expand=True, pady=6)
        pb1 = tk.Frame(pl, bg="#0d0f14"); pb1.pack(fill=tk.X)
        for m, col in [("op", "#0284c7"), ("deop", "#475569"), ("kick", "#d97706"), ("ban", "#ff2a6d")]:
            PillButton(pb1, text={"op":"👑 OP","deop":"⬇️ DEOP","kick":"👢 KICK","ban":"🔨 BAN"}[m], command=lambda x=m: self.act(x), bg=col, padx=6, pady=4, font=("Sans", 7, "bold")).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=1)

        self.show_tab("con")
        pc_dc = load_pcfg()
        self.dc_hook = tk.StringVar(value=os.environ.get("BEDROCKFORGE_DISCORD_WEBHOOK", pc_dc.get("dc_hook", "")))
        self.dc_tok = tk.StringVar(value=pc_dc.get("dc_tok", ""))
        self.dc_chan = tk.StringVar(value=pc_dc.get("dc_chan", ""))
        self.dc_admins = tk.StringVar(value=pc_dc.get("dc_admins", ""))
        self.dc_on = pc_dc.get("dc_on", False)
        self.dc_last_id = None
        self.poll_dc()
        self.check_gui_update()
        self.r.protocol("WM_DELETE_WINDOW", self.on_close)
        self.tick()

    def list_servers(self):
        extra = [d for d in sorted(os.listdir(SERVERS_DIR)) if os.path.isdir(os.path.join(SERVERS_DIR, d))]
        return ["default"] + extra

    def switch_server(self, name):
        global DIR, BDIR
        if self.p and self.p.poll() is None:
            messagebox.showwarning("Stop First", "Click STOP ALL before switching server profiles!")
            self.srv_var.set("default" if DIR == ROOT_DIR else os.path.basename(DIR))
            return
        DIR = ROOT_DIR if name == "default" else os.path.join(SERVERS_DIR, name)
        BDIR = os.path.join(DIR, "backups")
        os.makedirs(BDIR, exist_ok=True)
        self.log(self.con, f"🗂️ Switched active profile to [{name}] ({DIR})\n", "join")
        self.show_tab("con")

    def get_port(self):
        sp = os.path.join(DIR, "server.properties")
        if os.path.exists(sp):
            for l in open(sp).read().splitlines():
                if l.startswith("server-port="): return l.split("=", 1)[1].strip()
        return "19132"

    def del_server(self):
        name = self.srv_var.get()
        if name == "default": messagebox.showwarning("Protected", "Cannot delete the default server profile!"); return
        if self.p and self.p.poll() is None: messagebox.showwarning("Stop First", "Stop the server before deleting!"); return
        if messagebox.askyesno("Delete Server", f"Permanently delete server '{name}' and all its worlds/backups?"):
            shutil.rmtree(os.path.join(SERVERS_DIR, name), ignore_errors=True)
            m = self.srv_menu["menu"]; m.delete(0, "end")
            for s in self.list_servers(): m.add_command(label=s, command=lambda v=s: [self.srv_var.set(v), self.switch_server(v)])
            self.srv_var.set("default"); self.switch_server("default")

    def new_server(self):
        if self.p and self.p.poll() is None:
            messagebox.showwarning("Stop First", "Click STOP ALL before creating a new server!"); return
        raw = simpledialog.askstring("New Server Instance", "Instance name (letters/numbers, e.g. creative):")
        if not raw: return
        name = re.sub(r"[^a-zA-Z0-9_-]", "", raw.strip()).lower()
        if not name or name == "default": return
        dest = os.path.join(SERVERS_DIR, name)
        if os.path.exists(dest): messagebox.showerror("Exists", "That server name already exists!"); return
        os.makedirs(os.path.join(dest, "backups"), exist_ok=True)
        port = 19132 + 2 * len(self.list_servers())
        for item in os.listdir(ROOT_DIR):
            if item in ("worlds", "backups", "gui.py", "launch.sh"): continue
            src, dst = os.path.join(ROOT_DIR, item), os.path.join(dest, item)
            if os.path.isdir(src): shutil.copytree(src, dst)
            else: shutil.copy2(src, dst)
        sp = os.path.join(dest, "server.properties")
        if os.path.exists(sp):
            lines = []
            for l in open(sp).read().splitlines():
                if l.startswith("level-name="): l = f"level-name={name}"
                elif l.startswith("server-name="): l = f"server-name=BedrockForge - {name}"
                elif l.startswith("server-port="): l = f"server-port={port}"
                elif l.startswith("server-portv6="): l = f"server-portv6={port + 1}"
                lines.append(l)
            open(sp, "w").write("\n".join(lines) + "\n")
        m = self.srv_menu["menu"]
        m.delete(0, "end")
        for s in self.list_servers():
            m.add_command(label=s, command=lambda v=s: [self.srv_var.set(v), self.switch_server(v)])
        self.srv_var.set(name)
        self.switch_server(name)
        messagebox.showinfo("Created", f"Server '{name}' ready on UDP port {port}!")

    def open_menu(self, w, k):
        m = tk.Menu(self.r, tearoff=0, bg="#161922", fg="white", activebackground="#0284c7", activeforeground="white", bd=0, font=("Sans", 9, "bold"))
        for lbl, cmd in self.menus[k]: m.add_command(label=lbl, command=lambda c=cmd: self.send(c))
        m.tk_popup(w.winfo_rootx(), w.winfo_rooty() + w.winfo_height() + 2)

    def apply_theme(self):
        T = THEMES.get(self.theme_var.get(), THEMES["Cyber Teal"])
        self.r.configure(bg=T["bg"])
        def recolor(w):
            try:
                bg = w.cget("bg")
                if bg in [x["bg"] for x in THEMES.values()]: w.configure(bg=T["bg"])
                elif bg in [x["card"] for x in THEMES.values()]: w.configure(bg=T["card"])
                elif bg in [x["nav"] for x in THEMES.values()]: w.configure(bg=T["nav"])
                if isinstance(w, tk.Label) and w.cget("fg") in [x["pri"] for x in THEMES.values()]:
                    w.configure(fg=T["pri"])
            except Exception: pass
            for c in w.winfo_children(): recolor(c)
        recolor(self.r)
        st = ttk.Style()
        st.configure("G.Horizontal.TProgressbar", troughcolor=T["nav"], background=T["hi"])
        st.configure("B.Horizontal.TProgressbar", troughcolor=T["nav"], background=T["pri"])
        self.show_tab(self.cur_tab)

    def apply_lang(self):
        L = LANGS.get(self.lang.get(), LANGS["EN"])
        for k, b in self.tabs.items(): b.set_text(L[k])
        for k, b in self.top_btns.items(): b.set_text(L[k])
        for k, b in self.pwr_btns.items(): b.set_text(L[k])
        for k, b in self.menu_btns.items(): b.set_text(L[k])
        self.b_send.set_text(L["send"])
        self.b_xb.set_text(L["xb"])
        self.b_plain.set_text(L["plain_on"] if self.plain_mode else L["plain_off"])
        self.l_inst.config(text=L["inst"])
        self.b_new.set_text(L["new"])
        self.b_del.set_text(L["del"])
        self.b_tun.set_text(L["tun"])
        self.b_web.set_text(L["web_on"] if self.httpd else L["web_off"])

    def on_close(self):
        try:
            if self.httpd: self.httpd.shutdown()
            self.stop_all()
        except Exception: pass
        self.r.after(400, self.r.destroy)

    def check_gui_update(self):
        def _c():
            try:
                u = base64.b64decode("aHR0cHM6Ly9yYXcuZ2l0aHVidXNlcmNvbnRlbnQuY29tL3RvcmFubGludXgtZHJvaWQvYmVkcm9ja2ZvcmdlL21haW4vZ3VpLnB5").decode()
                req = urllib.request.Request(u, headers={"User-Agent": "BedrockForge-Updater"})
                code = urllib.request.urlopen(req, timeout=6).read().decode("utf-8", errors="ignore")
                hit = re.search(r'text="(v\d+\.\d+)"', code)
                cur = self.ver_lbl.cget("text").replace("⬆️ Update ", "").strip()
                if hit and hit.group(1) != cur:
                    nv = hit.group(1)
                    self.r.after(0, lambda v=nv, c=code: self.show_gui_upd(v, c))
            except Exception:
                pass
        threading.Thread(target=_c, daemon=True).start()

    def show_gui_upd(self, nv, new_code):
        self.ver_lbl.config(text=f"⬆️ Update {nv}", fg="#050507", bg="#00ff87", cursor="hand2")
        self.ver_lbl.bind("<Button-1>", lambda e: self.apply_gui_upd(nv, new_code))

    def apply_gui_upd(self, nv, new_code):
        if messagebox.askyesno("Update BedrockForge", f"Download and install BedrockForge {nv} now?"):
            try:
                compile(new_code, "gui.py", "exec")
                open(os.path.join(ROOT_DIR, "gui.py"), "w").write(new_code)
                messagebox.showinfo("Updated", f"Updated to {nv}! Restarting BedrockForge...")
                subprocess.Popen(["bash", os.path.join(ROOT_DIR, "launch.sh")])
                self.r.after(400, self.r.destroy)
            except Exception as err:
                messagebox.showerror("Update Failed", f"Invalid update file: {err}")

    def save_dc_cfg(self):
        pc = load_pcfg(); pc.update({"dc_hook": self.dc_hook.get().strip(), "dc_tok": self.dc_tok.get().strip(), "dc_chan": self.dc_chan.get().strip(), "dc_admins": self.dc_admins.get().strip(), "dc_on": self.dc_on}); save_pcfg(pc)
        self.b_dc_tog.set_text("🟢 Bridge: ON" if self.dc_on else "🔴 Bridge: OFF"); self.b_dc_tog.set_bg("#16a34a" if self.dc_on else "#334155")
        self.send_dc("BedrockForge v24.1 Discord Bridge Active!", force=True)
    def toggle_dc(self): self.dc_on = not self.dc_on; self.save_dc_cfg()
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
                        if t.startswith("!cmd ") and uid in [x.strip() for x in self.dc_admins.get().split(",")]:
                            self.r.after(0, lambda c=t[5:]: self.send(c)); self.send_dc(f"⚡ Executed: `{t[5:]}`")
                        elif t:
                            raw = json.dumps({"rawtext": [{"text": f"§9[Discord] §b{m['author']['username']}: §f{t[:120]}"}]})
                            self.r.after(0, lambda r=raw: self.send(f"tellraw @a {r}"))
                    if arr: self.dc_last_id = arr[0]["id"]
                except Exception: pass
            threading.Thread(target=_f, daemon=True).start()
        self.r.after(4000, self.poll_dc)
    def show_tab(self, key):
        self.cur_tab = key
        for k in ("con", "bak", "acc", "rad", "dsc", "cfg", "add", "wld", "sch", "cmd"):
            fr = getattr(self, f"f_{k}", None)
            if fr: fr.pack_forget()
        T = THEMES.get(getattr(self, "theme_var", None).get() if hasattr(self, "theme_var") else "Cyber Teal", THEMES["Cyber Teal"])
        for k, b in self.tabs.items(): b.set_bg(T["sec"] if k == key else T["nav"])
        if key in ("con", "acc", "rad", "dsc"):
            fr = getattr(self, f"f_{key}", None)
            if fr: fr.pack(fill=tk.BOTH, expand=True)
        elif key == "bak": self.ref_bak(); self.f_bak.pack(fill=tk.BOTH, expand=True)
        elif key == "cfg":
            self.cfg_txt.delete("1.0", tk.END)
            sp = os.path.join(DIR, "server.properties")
            if os.path.exists(sp): self.cfg_txt.insert("1.0", open(sp).read())
            self.f_cfg.pack(fill=tk.BOTH, expand=True)
        elif key == "add": self.ref_addons(); self.f_add.pack(fill=tk.BOTH, expand=True)
        elif key == "wld": self.f_wld.pack(fill=tk.BOTH, expand=True)
        elif key == "sch": self.f_sch.pack(fill=tk.BOTH, expand=True)
        elif key == "cmd": self.f_cmd.pack(fill=tk.BOTH, expand=True)

    def toggle_web(self):
        if self.httpd:
            self.httpd.shutdown(); self.httpd.server_close(); self.httpd = None
            self.b_web.set_text("🌐 Web Panel: OFF"); self.b_web.set_bg("#334155")
            self.log(self.con, "🌐 Remote Web Panel stopped.\n", "warn")
            return
        self.web_pin = os.environ.get("BEDROCKFORGE_PIN") or f"{random.randint(100000, 999999)}"
        app = self
        HTML = """<!doctype html><html><head><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>BedrockForge Web</title>
<style>body{background:#050507;color:#e2e8f0;font-family:sans-serif;max-width:760px;margin:20px auto;padding:12px}
.card{background:#0d0f14;padding:16px;border-radius:12px;margin-bottom:12px}button{background:#0284c7;color:#fff;border:0;padding:10px 14px;border-radius:8px;font-weight:bold;margin:4px;cursor:pointer}
.g{background:#16a34a}.o{background:#d97706}.r{background:#ff2a6d}.p{background:#9b5de5}pre{background:#030305;padding:12px;border-radius:8px;height:240px;overflow:auto;font-size:12px}
input{background:#161922;color:#fff;border:0;padding:10px;border-radius:8px;width:70%}</style></head><body>
<div class=card><h2 style="color:#00f5d4;margin:0">⬡ BEDROCKFORGE WEB PANEL</h2><p id=st>Loading...</p>
<button class=g onclick="act('start')">▶ Start</button><button class=o onclick="act('restart')">↻ Restart</button>
<button class=r onclick="act('stop')">■ Stop</button><button class=p onclick="act('backup')">💾 Backup</button><button onclick="act('xbox')">🎮 Xbox</button></div>
<div class=card><pre id=lg></pre><input id=cm placeholder="Server command..."><button onclick="snd()">Send</button></div>
<script>const pin=prompt("Enter 6-digit BedrockForge PIN:");
async function api(u,b){const r=await fetch(u,{method:b?"POST":"GET",headers:{"X-Pin":pin,"Content-Type":"application/json"},body:b?JSON.stringify(b):null});if(r.status===403)document.body.innerHTML="<h2>Invalid PIN</h2>";return r.json()}
async function ref(){const d=await api("/api/status");document.getElementById("st").textContent=`Instance: ${d.srv} | Port: ${d.port} | ${d.online?"ONLINE":"OFFLINE"} | CPU: ${d.cpu}% | RAM: ${d.ram}% | Players: ${d.players.join(", ")||"0"}`;const l=document.getElementById("lg");l.textContent=d.logs.join("\n");l.scrollTop=l.scrollHeight}
async function act(a){await api("/api/action",{action:a});ref()}
async function snd(){const i=document.getElementById("cm");if(i.value){await api("/api/cmd",{cmd:i.value});i.value="";ref()}}
setInterval(ref,2000);ref();</script></body></html>"""
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a): pass
            def _json(self, code, obj):
                self.send_response(code); self.send_header("Content-Type", "application/json"); self.end_headers()
                self.wfile.write(json.dumps(obj).encode())
            def do_GET(self):
                if self.path == "/":
                    self.send_response(200); self.send_header("Content-Type", "text/html"); self.end_headers()
                    self.wfile.write(HTML.encode()); return
                if self.headers.get("X-Pin") != app.web_pin: return self._json(403, {"err": "bad pin"})
                if self.path == "/api/status":
                    on = bool(app.p and app.p.poll() is None)
                    self._json(200, {"srv": app.srv_var.get(), "port": app.get_port(), "online": on, "cpu": round(psutil.cpu_percent()), "ram": round(psutil.virtual_memory().percent), "players": sorted(app.players), "logs": app.log_buf})
            def do_POST(self):
                if self.headers.get("X-Pin") != app.web_pin: return self._json(403, {"err": "bad pin"})
                data = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or "{}")
                if self.path == "/api/action":
                    fn = {"start": app.start_all, "restart": app.restart, "stop": app.stop_all, "backup": app.backup, "xbox": app.toggle_xb}.get(data.get("action"))
                    if fn: app.r.after(0, fn)
                elif self.path == "/api/cmd" and data.get("cmd"):
                    app.r.after(0, lambda c=data["cmd"]: app.send(c))
                self._json(200, {"ok": True})
        wport = int(os.environ.get("BEDROCKFORGE_PORT", "8080"))
        self.httpd = ThreadingHTTPServer(("0.0.0.0", wport), Handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.b_web.set_text("🌐 Web Panel: ON"); self.b_web.set_bg("#16a34a")
        self.r.clipboard_clear(); self.r.clipboard_append(self.web_pin)
        self.log(self.con, f"🌐 Web Panel live on http://localhost:8080 | PIN: {self.web_pin} (copied!)\n", "join")
        messagebox.showinfo("Web Control Panel Live", f"Open in browser: http://localhost:8080\n\n6-Digit Access PIN: {self.web_pin}\n(Copied to clipboard!)")

    def fix_tunnel(self):
        self.log(self.con, "🌐 Restarting Playit.gg tunnel...\n", "cmd")
        def _t():
            try:
                if os.name == "nt": subprocess.run(["taskkill", "/F", "/IM", "playit.exe"], capture_output=True)
                else: subprocess.run(["sudo", "systemctl", "restart", "playit"], check=True)
                self.r.after(0, lambda: self.log(self.con, "✅ Playit.gg tunnel restarted!\n", "join"))
            except Exception as e:
                self.r.after(0, lambda: self.log(self.con, f"❌ Tunnel restart failed: {e}\n", "err"))
        threading.Thread(target=_t, daemon=True).start()

    def copy_ip(self):
        self.r.clipboard_clear(); self.r.clipboard_append("your-tunnel.ply.gg:19132")
        self.log(self.con, "[PANEL] Copied your-tunnel.ply.gg:19132\n", "join")

    def announce(self):
        msg = simpledialog.askstring("Announce", "Broadcast message in gold chat:")
        if msg: self.send(f'tellraw @a {{"rawtext":[{{"text":"§6§l[ANNOUNCEMENT] §f{msg}"}}]}}')

    def log(self, box, t, tag=None):
        if not tag:
            tag = "err" if "ERROR" in t else "warn" if "WARN" in t else "join" if ("Player " in t or "Auth" in t or "Session" in t) else "info"
        box.config(state=tk.NORMAL); box.insert(tk.END, t, tag); box.see(tk.END); box.config(state=tk.DISABLED)
        if box is self.con: self.log_buf = (self.log_buf + [t.strip()])[-60:]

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

    def toggle_plain(self):
        self.plain_mode = not self.plain_mode
        self.b_plain.set_text(LANGS.get(self.lang.get(), LANGS["EN"])["plain_on" if self.plain_mode else "plain_off"])
        self.b_plain.set_bg("#0d9488" if self.plain_mode else "#475569")

    def humanize_srv(self, l):
        if not self.plain_mode: return l, None
        s = l.strip()
        if not s or any(k in s for k in ("NO LOG FILE!", "setting up server logging", "Content logging", "json schema")): return "", None
        m = re.search(r"Player connected:\s*([^,]+),", s)
        if m: return f"🟢 {m.group(1).strip()} joined the server\n", "join"
        m = re.search(r"Player disconnected:\s*([^,]+),", s)
        if m: return f"🔴 {m.group(1).strip()} left the server\n", "warn"
        if "Server started." in s: return "✅ Server is live and ready for players!\n", "join"
        if "Version:" in s: return f"ℹ️ Bedrock Engine {s.split('Version:',1)[1].strip()}\n", "info"
        if "Saving..." in s: return "💾 Saving world data...\n", "info"
        if "Changes to the level are resumed" in s: return "✅ World backup complete!\n", "join"
        if "Server stop requested" in s: return "🛑 Shutting down server safely...\n", "warn"
        if "Quit correctly" in s: return "💤 Server stopped cleanly.\n", "info"
        if "Address already in use" in s: return "⚠️ Port 19132 is busy! Click STOP ALL first.\n", "err"
        if "ERROR" in s: return f"❌ Server Error: {s.split('ERROR]')[-1].strip()}\n", "err"
        return "", None

    def humanize_xb(self, l):
        if not self.plain_mode: return l, None
        s = l.strip()
        if not s: return "", None
        m = re.search(r"(https://\S+).*?([A-Z0-9]{6,10})", s)
        if "microsoft.com" in s.lower() and m:
            url, code = m.group(1), m.group(2)
            self.r.after(0, lambda u=url, c=code: [self.r.clipboard_clear(), self.r.clipboard_append(c), messagebox.showinfo("Xbox Login Required", f"Code {c} copied!\n\nOpen: {u}\nCode: {c}")])
            return f"🔑 Xbox Login Required! Code {code} copied — open {url}\n", "warn"
        if "Session" in s or "Announcing" in s or "ready" in s.lower(): return "🎮 Xbox Friends broadcast is active!\n", "join"
        if "Exception" in s or "Error" in s: return f"❌ Xbox Bridge Error: {s[:90]}\n", "err"
        return "", None

    def read_srv(self):
        for l in self.p.stdout:
            m1, m2 = re.search(r"Player connected:\s*([^,]+),", l), re.search(r"Player disconnected:\s*([^,]+),", l)
            if m1: self.players.add(m1.group(1).strip()); self.r.after(0, self.ref_pl)
            if m2: self.players.discard(m2.group(1).strip()); self.r.after(0, self.ref_pl)
            msg, tag = self.humanize_srv(l)
            if msg: self.r.after(0, self.log, self.con, msg, tag)
        self.t0 = None; self.players.clear(); self.r.after(0, self.ref_pl)

    def read_xb(self):
        for l in self.xp.stdout:
            msg, tag = self.humanize_xb(l)
            if msg: self.r.after(0, self.log, self.xcon, msg, tag)

    def ref_pl(self):
        self.plist.delete(0, tk.END)
        for pl in sorted(self.players): self.plist.insert(tk.END, pl)
        self.l_pl.config(text=f"👥 PLAYERS ({len(self.players)})")

    def act(self, m):
        sel = self.plist.curselection()
        n = self.plist.get(sel) if sel else simpledialog.askstring(m.upper(), "Exact Gamertag:")
        if not n: return
        cmds = {"op": f'op "{n}"', "deop": f'deop "{n}"', "kick": f'kick "{n}" Kicked', "ban": f'kick "{n}" Banned\nban "{n}"'}
        for line in cmds[m].splitlines(): self.send(line)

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
            self.blist.insert(tk.END, f"{f}  ({os.path.getsize(os.path.join(BDIR, f))/1048576:.1f} MB)")

    def restore_bak(self):
        if self.p and self.p.poll() is None: messagebox.showwarning("Stop First", "Stop server first!"); return
        sel = self.blist.curselection()
        if not sel: return
        fname = self.blist.get(sel).split("  (")[0]
        if messagebox.askyesno("Restore", f"Restore {fname}?"):
            shutil.rmtree(os.path.join(DIR, "worlds"), ignore_errors=True)
            with zipfile.ZipFile(os.path.join(BDIR, fname), "r") as zf: zf.extractall(DIR)
            messagebox.showinfo("Restored", "World restored!")

    def del_bak(self):
        sel = self.blist.curselection()
        if sel: os.remove(os.path.join(BDIR, self.blist.get(sel).split("  (")[0])); self.ref_bak()

    def save_cfg(self):
        open(os.path.join(DIR, "server.properties"), "w").write(self.cfg_txt.get("1.0", tk.END))
        self.restart(); self.show_tab("con")

    def add_allow(self):
        n = simpledialog.askstring("Allowlist", "Gamertag to allow:")
        if n: self.send(f'allowlist add "{n}"')

    def ref_addons(self):
        self.alist.delete(0, tk.END)
        for d in ("behavior_packs", "resource_packs"):
            p = os.path.join(DIR, d)
            if os.path.exists(p):
                for x in sorted(os.listdir(p)): self.alist.insert(tk.END, f"[{d}] {x}")

    def install_addon(self):
        f = filedialog.askopenfilename(filetypes=[("Minecraft Packs", "*.mcpack *.mcaddon *.zip")])
        if not f: return
        dest = os.path.join(DIR, "behavior_packs", os.path.splitext(os.path.basename(f))[0])
        with zipfile.ZipFile(f, "r") as zf: zf.extractall(dest)
        self.ref_addons(); messagebox.showinfo("Installed", "Pack extracted to behavior_packs!")

    def apply_world(self):
        if self.p and self.p.poll() is None: messagebox.showwarning("Stop First", "Stop server first!"); return
        sp = os.path.join(DIR, "server.properties")
        lines = open(sp).read().splitlines()
        out = []
        for l in lines:
            if l.startswith("level-name="): l = f"level-name={self.w_name.get().strip()}"
            elif l.startswith("level-seed="): l = f"level-seed={self.w_seed.get().strip()}"
            out.append(l)
        open(sp, "w").write("\n".join(out) + "\n")
        messagebox.showinfo("Saved", "World settings updated!")

    def install_builtin_mod(self, mod_id):
        src = os.path.join(ROOT_DIR, "builtin_mods", mod_id)
        if not os.path.isdir(src): return
        mf = json.load(open(os.path.join(src, "manifest.json")))
        hdr = mf.get("header", {})
        uid, v, title = hdr.get("uuid"), hdr.get("version", list((1, 0, 0))), hdr.get("name", mod_id)
        dest = os.path.join(DIR, "behavior_packs", mod_id)
        shutil.rmtree(dest, ignore_errors=True); shutil.copytree(src, dest)
        wdir = os.path.join(DIR, "worlds")
        if os.path.exists(wdir) and uid:
            for w in os.listdir(wdir):
                wp = os.path.join(wdir, w)
                if not os.path.isdir(wp): continue
                jp = os.path.join(wp, "world_behavior_packs.json")
                try: arr = json.load(open(jp))
                except Exception: arr = []
                if not any(x.get("pack_id") == uid for x in arr):
                    arr.append({"pack_id": uid, "version": v})
                    json.dump(arr, open(jp, "w"), indent=2)
        self.ref_ad()
        messagebox.showinfo("Mod Installed", f"✅ {title} installed & activated!\nRestart your server to load it in-game.")

    def open_mod_hub(self):
        win = tk.Toplevel(self.r); win.title("BedrockForge // Popular Mods"); win.geometry("680x560"); win.configure(bg="#050507")
        tk.Label(win, text="🧩 POPULAR BEDROCK SERVER MODS", fg="#00f5d4", bg="#050507", font=("Sans", 12, "bold")).pack(pady=(14, 2))
        tk.Label(win, text="1-click built-in mods (zero client downloads) or import an external .mcaddon / .mcpack", fg="#94a3b8", bg="#050507", font=("Sans", 8)).pack(pady=(0, 10))
        wrap = tk.Frame(win, bg="#050507"); wrap.pack(fill=tk.BOTH, expand=True, padx=16)
        cv = tk.Canvas(wrap, bg="#050507", highlightthickness=0); sb = ttk.Scrollbar(wrap, orient="vertical", command=cv.yview)
        inner = tk.Frame(cv, bg="#050507"); inner.bind("<Configure>", lambda e: cv.configure(scrollregion=cv.bbox("all")))
        cv.create_window((0, 0), window=inner, anchor="nw", width=625); cv.configure(yscrollcommand=sb.set)
        cv.pack(side=tk.LEFT, fill=tk.BOTH, expand=True); sb.pack(side=tk.RIGHT, fill=tk.Y)
        bdir = os.path.join(ROOT_DIR, "builtin_mods")
        for mid in sorted(os.listdir(bdir)) if os.path.isdir(bdir) else []:
            mp = os.path.join(bdir, mid, "manifest.json")
            if not os.path.exists(mp): continue
            hdr = json.load(open(mp)).get("header", {})
            row = tk.Frame(inner, bg="#0d0f14", padx=14, pady=9, highlightbackground="#1e2433", highlightthickness=1); row.pack(fill=tk.X, pady=4)
            info = tk.Frame(row, bg="#0d0f14"); info.pack(side=tk.LEFT, fill=tk.X, expand=True)
            tk.Label(info, text=hdr.get("name", mid), fg="#00ff87", bg="#0d0f14", font=("Sans", 10, "bold")).pack(anchor="w")
            tk.Label(info, text=hdr.get("description", ""), fg="#94a3b8", bg="#0d0f14", font=("Sans", 8)).pack(anchor="w")
            PillButton(row, text="⬇ Install", command=lambda i=mid: self.install_builtin_mod(i), bg="#0284c7", padx=12, pady=6).pack(side=tk.RIGHT)
        bot = tk.Frame(win, bg="#050507", pady=12); bot.pack(fill=tk.X, padx=18)
        PillButton(bot, text="📂 External Mod (.mcaddon / .mcpack)", command=lambda: [win.destroy(), self.import_addon()], bg="#16a34a", padx=14, pady=8).pack(side=tk.LEFT)
        PillButton(bot, text="🌐 Browse CurseForge", command=lambda: webbrowser.open("https://curseforge.com"), bg="#334155", padx=14, pady=8).pack(side=tk.RIGHT)

    def update_mc(self):
        if self.p and self.p.poll() is None: messagebox.showwarning("Stop First", "Stop server first!"); return
        self.log(self.con, "[UPDATE] Checking Mojang API...\n", "cmd")
        def _u():
            try:
                api = base64.b64decode("aHR0cHM6Ly9uZXQtc2Vjb25kYXJ5LndlYi5taW5lY3JhZnQtc2VydmljZXMubmV0L2FwaS92MS4wL2Rvd25sb2FkL2xpbmtz").decode()
                d = json.loads(urllib.request.urlopen(api).read())
                url = [x["downloadUrl"] for x in d["result"]["links"] if x["downloadType"] == "serverBedrockLinux"][0]
                uz = os.path.join(DIR, "update.zip")
                subprocess.check_call(["curl", "-fLs", "-A", "Mozilla/5.0", url, "-o", uz])
                with zipfile.ZipFile(uz, "r") as zf:
                    for m in zf.namelist():
                        if m not in ("server.properties", "allowlist.json", "permissions.json"): zf.extract(m, DIR)
                os.remove(uz); os.chmod(os.path.join(DIR, "bedrock_server"), 0o755)
                self.r.after(0, lambda: self.log(self.con, "[UPDATE] Bedrock Server updated cleanly!\n", "join"))
            except Exception as e:
                self.r.after(0, lambda: self.log(self.con, f"[UPDATE ERROR] {e}\n", "err"))
        threading.Thread(target=_u, daemon=True).start()

    def tick(self):
        cpu, ram = psutil.cpu_percent(), psutil.virtual_memory().percent
        self.l_cpu.config(text=f"⚡ CPU: {cpu:.0f}%"); self.b_cpu["value"] = cpu
        self.l_ram.config(text=f"🧠 RAM: {ram:.0f}%"); self.b_ram["value"] = ram
        on = self.p and self.p.poll() is None
        self.pill.config(text="\u25cf ONLINE" if on else "\u25cf OFFLINE", fg="#00ff87" if on else "#ff2a6d")
        if on and self.t0:
            s = int(time.time() - self.t0)
            self.l_up.config(text=f"⏱️ UPTIME: {s//3600:02d}:{(s%3600)//60:02d}:{s%60:02d}")
            now = time.time()
            if self.v_bak.get() and now - self.last_bak > 1800: self.last_bak = now; self.backup()
            if self.v_rst.get() and now - self.last_rst > 21600: self.last_rst = now; self.restart()
            if self.v_tip.get() and now - self.last_tip > 900: self.last_tip = now; self.send('tellraw @a {"rawtext":[{"text":"§b[TIP] §fUse /donuthelp to view all custom server commands!"}]}')
            if self.v_ram.get() and ram >= 85 and now - self.last_ram_guard > 180:
                self.last_ram_guard = now
                self.log(self.con, f"🛡️ RAM Guard triggered ({ram:.0f}% RAM) — clearing ground items in 10s...\n", "warn")
                self.send('tellraw @a {"rawtext":[{"text":"§e[RAM GUARD] §fHigh Chromebook memory — clearing ground items in 10 seconds!"}]}')
                self.r.after(10000, lambda: [self.send("kill @e[type=item]"), gc.collect(), self.log(self.con, "✅ RAM Guard sweep complete!\n", "join")])
                if ram >= 93: self.backup()
        tun = any("playit" in (x.info.get("name") or "").lower() for x in psutil.process_iter(["name"]))
        self.tpill.config(text="🌐 TUNNEL: ON" if tun else "❌ TUNNEL: OFF", fg="#00ff87" if tun else "#ff2a6d")
        self.r.after(1500, self.tick)



    def update_mc(self):
        if self.p and self.p.poll() is None: messagebox.showwarning("Stop First", "Stop server first!"); return
        self.log(self.con, "[UPDATE] Checking Mojang API...\n", "cmd")
        def _u():
            try:
                api = base64.b64decode("aHR0cHM6Ly9uZXQtc2Vjb25kYXJ5LndlYi5taW5lY3JhZnQtc2VydmljZXMubmV0L2FwaS92MS4wL2Rvd25sb2FkL2xpbmtz").decode()
                d = json.loads(urllib.request.urlopen(api).read())
                url = [x["downloadUrl"] for x in d["result"]["links"] if x["downloadType"] == "serverBedrockLinux"][0]
                uz = os.path.join(DIR, "update.zip")
                subprocess.check_call(["curl", "-fLs", "-A", "Mozilla/5.0", url, "-o", uz])
                with zipfile.ZipFile(uz, "r") as zf:
                    for m in zf.namelist():
                        if m not in ("server.properties", "allowlist.json", "permissions.json"): zf.extract(m, DIR)
                os.remove(uz); os.chmod(os.path.join(DIR, "bedrock_server"), 0o755)
                self.r.after(0, lambda: self.log(self.con, "[UPDATE] Bedrock Server updated cleanly!\n", "join"))
            except Exception as e:
                self.r.after(0, lambda: self.log(self.con, f"[UPDATE ERROR] {e}\n", "err"))
        threading.Thread(target=_u, daemon=True).start()

    def tick(self):
        cpu, ram = psutil.cpu_percent(), psutil.virtual_memory().percent
        self.l_cpu.config(text=f"⚡ CPU: {cpu:.0f}%"); self.b_cpu["value"] = cpu
        self.l_ram.config(text=f"🧠 RAM: {ram:.0f}%"); self.b_ram["value"] = ram
        on = self.p and self.p.poll() is None
        self.pill.config(text="\u25cf ONLINE" if on else "\u25cf OFFLINE", fg="#00ff87" if on else "#ff2a6d")
        if on and self.t0:
            s = int(time.time() - self.t0)
            self.l_up.config(text=f"⏱️ UPTIME: {s//3600:02d}:{(s%3600)//60:02d}:{s%60:02d}")
            now = time.time()
            if self.v_bak.get() and now - self.last_bak > 1800: self.last_bak = now; self.backup()
            if self.v_rst.get() and now - self.last_rst > 21600: self.last_rst = now; self.restart()
            if self.v_tip.get() and now - self.last_tip > 900: self.last_tip = now; self.send('tellraw @a {"rawtext":[{"text":"§b[TIP] §fUse /donuthelp to view all custom server commands!"}]}')
        self.r.after(1500, self.tick)

def run_headless(srv_name="default", port=8080):
    srv_name = os.environ.get("BEDROCKFORGE_SERVER", srv_name)
    port = int(os.environ.get("BEDROCKFORGE_PORT", str(port)))
    global DIR, BDIR
    if srv_name != "default" and os.path.isdir(os.path.join(SERVERS_DIR, srv_name)):
        DIR = os.path.join(SERVERS_DIR, srv_name)
        BDIR = os.path.join(DIR, "backups")
        os.makedirs(BDIR, exist_ok=True)
    pin = os.environ.get("BEDROCKFORGE_PIN") or f"{random.randint(100000, 999999)}"
    logs, players, proc, xproc, want = [], set(), [None], [None], [True]

    def add_log(msg):
        print(msg, end="", flush=True)
        logs[:] = (logs + [msg.strip()])[-80:]

    def start_srv():
        if proc[0] and proc[0].poll() is None: return
        env = os.environ.copy()
        if os.name != "nt": env["LD_LIBRARY_PATH"] = "."
        exe = "bedrock_server.exe" if os.name == "nt" else "./bedrock_server"
        proc[0] = subprocess.Popen([exe], cwd=DIR, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
        def _r():
            for l in proc[0].stdout:
                m1, m2 = re.search(r"Player connected:\s*([^,]+),", l), re.search(r"Player disconnected:\s*([^,]+),", l)
                if m1: players.add(m1.group(1).strip())
                if m2: players.discard(m2.group(1).strip())
                add_log(l)
            players.clear()
            if want[0]:
                add_log("[WATCHDOG] Server exited unexpectedly — restarting in 4s...\n")
                time.sleep(4)
                if want[0]: start_srv()
        threading.Thread(target=_r, daemon=True).start()

    def send_cmd(c):
        if proc[0] and proc[0].poll() is None:
            proc[0].stdin.write(c + "\n"); proc[0].stdin.flush()

    def do_backup():
        send_cmd("save hold"); time.sleep(1.5)
        zf = os.path.join(BDIR, f"headless_{time.strftime('%Y%m%d_%H%M%S')}.zip")
        with zipfile.ZipFile(zf, "w", zipfile.ZIP_DEFLATED) as z:
            wp = os.path.join(DIR, "worlds")
            for rt, _, fs in os.walk(wp):
                for f in fs: z.write(os.path.join(rt, f), os.path.relpath(os.path.join(rt, f), DIR))
        send_cmd("save resume"); add_log(f"[BACKUP] Saved {os.path.basename(zf)}\n")

    HTML = """<!doctype html><html><head><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>BedrockForge Headless</title>
<style>body{background:#050507;color:#e2e8f0;font-family:sans-serif;max-width:760px;margin:20px auto;padding:12px}
.card{background:#0d0f14;padding:16px;border-radius:12px;margin-bottom:12px}button{background:#0284c7;color:#fff;border:0;padding:10px 14px;border-radius:8px;font-weight:bold;margin:4px;cursor:pointer}
.g{background:#16a34a}.r{background:#ff2a6d}.p{background:#9b5de5}pre{background:#030305;padding:12px;border-radius:8px;height:260px;overflow:auto;font-size:12px}
input{background:#161922;color:#fff;border:0;padding:10px;border-radius:8px;width:70%}</style></head><body>
<div class=card><h2 style="color:#00f5d4;margin:0">⬡ BEDROCKFORGE HEADLESS NODE</h2><p id=st>Loading...</p>
<button class=g onclick="act('start')">▶ Start</button><button class=r onclick="act('stop')">■ Stop</button><button class=p onclick="act('backup')">💾 Backup</button><button onclick="act('xbox')">🎮 Xbox</button></div>
<div class=card><pre id=lg></pre><input id=cm placeholder="Server command..."><button onclick="snd()">Send</button></div>
<script>const pin=prompt("Enter 6-digit BedrockForge PIN:");
async function api(u,b){const r=await fetch(u,{method:b?"POST":"GET",headers:{"X-Pin":pin,"Content-Type":"application/json"},body:b?JSON.stringify(b):null});if(r.status===403)document.body.innerHTML="<h2>Invalid PIN</h2>";return r.json()}
async function ref(){const d=await api("/api/status");document.getElementById("st").textContent=`Instance: ${d.srv} | ${d.online?"ONLINE":"OFFLINE"} | CPU: ${d.cpu}% | RAM: ${d.ram}% | Players: ${d.players.join(", ")||"0"}`;const l=document.getElementById("lg");l.textContent=d.logs.join("\n");l.scrollTop=l.scrollHeight}
async function act(a){await api("/api/action",{action:a});ref()}
async function snd(){const i=document.getElementById("cm");if(i.value){await api("/api/cmd",{cmd:i.value});i.value="";ref()}}
setInterval(ref,2000);ref();</script></body></html>"""

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def _j(self, c, o):
            self.send_response(c); self.send_header("Content-Type", "application/json"); self.end_headers(); self.wfile.write(json.dumps(o).encode())
        def do_GET(self):
            if self.path == "/":
                self.send_response(200); self.send_header("Content-Type", "text/html"); self.end_headers(); self.wfile.write(HTML.encode()); return
            if self.headers.get("X-Pin") != pin: return self._j(403, {"err": "bad pin"})
            if self.path == "/api/status":
                self._j(200, {"srv": srv_name, "online": bool(proc[0] and proc[0].poll() is None), "cpu": round(psutil.cpu_percent()), "ram": round(psutil.virtual_memory().percent), "players": sorted(players), "logs": logs})
        def do_POST(self):
            if self.headers.get("X-Pin") != pin: return self._j(403, {"err": "bad pin"})
            d = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or "{}")
            if self.path == "/api/action":
                a = d.get("action")
                if a == "start": want[0] = True; start_srv()
                elif a == "stop": want[0] = False; send_cmd("stop")
                elif a == "backup": threading.Thread(target=do_backup, daemon=True).start()
            elif self.path == "/api/cmd" and d.get("cmd"): send_cmd(d["cmd"])
            self._j(200, {"ok": True})

    start_srv()
    httpd = ThreadingHTTPServer(("0.0.0.0", port), H)
    print(f"\n=== BedrockForge v18.3 Headless Mode ===\nInstance: {srv_name} | Web UI: http://0.0.0:{port} | PIN: {pin}\nPress Ctrl+C to stop safely.\n", flush=True)
    try: httpd.serve_forever()
    except KeyboardInterrupt:
        send_cmd("stop"); time.sleep(2); httpd.shutdown()

if __name__ == "__main__":
    if "--headless" in sys.argv:
        srv = sys.argv[sys.argv.index("--server") + 1] if "--server" in sys.argv and len(sys.argv) > sys.argv.index("--server") + 1 else "default"
        run_headless(srv)
    else:
        root = tk.Tk()
        UltimatePanel(root)
        root.mainloop()
