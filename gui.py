"""Hoshicorn / AI Lokal: jendela chat (tkinter, tema Capricorn Celestial Midnight)."""
import queue
import re
import sys
import threading
import time
import tkinter as tk
from tkinter import ttk, messagebox

import core
import mascot
import security
import sembunyi
import ui_theme as T
from ui_theme import C, FONT

BRAINS = [("lokal", "Lokal (Ollama)"), ("claude", "Claude"), ("gemini", "Gemini"), ("chatgpt", "ChatGPT")]
KEY2LABEL = dict(BRAINS)
LABEL2KEY = {l: k for k, l in BRAINS}
RE_CEK = re.compile(r"\b(cek|periksa|scan|pindai)\b.*\b(keamanan|laptop|komputer|virus|malware)\b|\bada virus\b", re.I)
WARN = "#e0b050"
_mutex = None


def csv(s, fallback):
    v = [x.strip().lower() for x in s.split(",") if x.strip()]
    return v or fallback


class App:
    def __init__(self, root, startup=False):
        self.root = root
        self.cfg = core.load_config()
        self.ikon = None
        if not startup:
            self.cfg["mode_sembunyi"] = False
            core.save_config(self.cfg)
        (core.data_dir() / "tampilkan").unlink(missing_ok=True)
        root.after(1000, self.cek_panggilan)
        self.ringkas = bool(startup and (self.cfg.get("mode_sembunyi") or (
            self.cfg.get("mulai_ringkas") and self.cfg.get("maskot_tampil"))))
        if self.ringkas:
            root.withdraw()
        self.history = core.load_memory()
        self.q = queue.Queue()
        self.ready = False
        self.busy = False
        self.asleep = False
        self.consent_screen = False
        self.ctl = None
        self.mascot = None
        self._spoke = False
        self.from_cloud = False
        self._tts = None
        self.bubbles = []
        self.cur_bubble = None
        self._tok = []
        self._last_kind = None
        self._cfg_after = None
        self._logo = None

        root.title(self.cfg["nama_ai"])
        root.geometry("960x640")
        root.minsize(880, 520)
        root.configure(bg=C["bg_main"])
        T.set_icon(root)
        T.dark_titlebar(root)
        T.setup_styles(root)
        self.build_header()
        self.build_bottom()  # dipasang sebelum body agar input selalu terlihat
        self.build_body()

        root.protocol("WM_DELETE_WINDOW", self.on_close_button)
        root.bind("<Escape>", lambda e: self.stop_reply())
        root.after(100, self.poll)
        root.after(300, self.start_mascot)
        threading.Thread(target=self.setup, daemon=True).start()
        threading.Thread(target=self.net_loop, daemon=True).start()
        threading.Thread(target=self.monitor_loop, daemon=True).start()

    # ---------- tampilan ----------
    def build_header(self):
        logo = bgimg = None
        if T.HAS_PIL:
            try:
                logo = T.ImageTk.PhotoImage(T.Image.open(T.asset("logo_png")).resize((40, 40), T.Image.Resampling.LANCZOS))
                self._logo = logo
                bgimg = T.Image.open(T.asset("header_bg_png")).convert("RGBA")
            except Exception:
                pass
        self.header = h = T.Header(self.root, self.cfg["nama_ai"], logo, bgimg)
        h.pack(fill="x")
        self.brain_var = tk.StringVar(value=KEY2LABEL.get(self.cfg.get("otak", "lokal"), "Lokal (Ollama)"))
        cb = ttk.Combobox(h, textvariable=self.brain_var, values=[l for _, l in BRAINS], state="readonly",
                          width=16, style="Hoshicorn.TCombobox")
        cb.bind("<<ComboboxSelected>>", lambda e: (self.on_brain(), cb.selection_clear()))
        h.attach_combo(cb)
        h.add_button("sec", "Keamanan  ▾", self.menu_keamanan)
        h.add_button("clear", "Hapus ingatan", self.reset_memory)
        h.add_button("set", "Pengaturan", self.open_settings)

    def build_body(self):
        body = tk.Frame(self.root, bg=C["bg_main"])
        body.pack(fill="both", expand=True, padx=14, pady=(12, 4))
        self.card = card = tk.Frame(body, bg=C["bg_surface"], highlightbackground=C["border"], highlightthickness=1)
        card.pack(fill="both", expand=True)
        self.status_lbl = tk.Label(card, text="", bg=C["bg_surface"], fg=C["text_secondary"], font=(FONT, 9), anchor="w")
        self.status_lbl.pack(side="bottom", fill="x", padx=16, pady=(0, 8))
        self.bar = ttk.Progressbar(card, mode="determinate", maximum=100, style="Hoshicorn.Horizontal.TProgressbar")
        sb = ttk.Scrollbar(card, orient="vertical", style="Hoshicorn.Vertical.TScrollbar")
        sb.pack(side="right", fill="y", padx=(0, 3), pady=3)
        self.chat = tk.Text(card, bg=C["bg_surface"], fg=C["text_primary"], insertbackground=C["accent_ice"],
                            relief="flat", bd=0, highlightthickness=0, wrap="word", font=(FONT, 10), padx=16, pady=14,
                            height=1, state="disabled", selectbackground=C["bg_hover"], cursor="arrow",
                            yscrollcommand=sb.set)
        sb.config(command=self.chat.yview)
        self.chat.pack(side="left", fill="both", expand=True)
        self.chat.tag_configure("left", justify="left", spacing1=5, spacing3=5, lmargin1=2, lmargin2=2)
        self.chat.tag_configure("right", justify="right", spacing1=5, spacing3=5, rmargin=2)
        self.chat.tag_configure("sys", foreground=WARN, font=(FONT, 9, "italic"), spacing1=3, spacing3=3)
        self.chat.tag_configure("rep", foreground=C["text_primary"], font=("Consolas", 9), background=C["bg_input"],
                                lmargin1=10, lmargin2=10, spacing1=1, spacing3=1)
        self.chat.bind("<Configure>", self.on_chat_resize)

    def build_bottom(self):
        self.bottom = bottom = tk.Frame(self.root, bg=C["bg_main"])
        bottom.pack(side="bottom", fill="x", padx=14, pady=(4, 14))
        self.entry = T.RoundEntry(bottom, f"Ketik pesan untuk {self.cfg['nama_ai']}...")
        self.entry.pack(side="left", fill="x", expand=True, padx=(0, 10))
        self.entry.bind("<Return>", self.send)
        self.force_search = tk.BooleanVar(value=False)
        self.screen_var = tk.BooleanVar(value=False)
        for text, var in (("Cari web", self.force_search), ("Lihat layar", self.screen_var)):
            tk.Checkbutton(bottom, text=text, variable=var, bg=C["bg_main"], fg=C["text_secondary"],
                           selectcolor=C["bg_input"], activebackground=C["bg_main"], activeforeground=C["text_primary"],
                           font=(FONT, 9), bd=0, highlightthickness=0).pack(side="left", padx=4)
        self.send_btn = T.RButton(bottom, "Kirim", self.on_send_btn, kind="primary", padx=18, pady=10, radius=12,
                                  min_width=104)
        self.send_btn.pack(side="left", padx=(8, 0))

    # ---------- balon & teks di chat ----------
    def maxw(self):
        w = self.chat.winfo_width()
        return 520 if w < 100 else max(300, min(680, int(w * 0.72)))

    def wheel(self, e):
        num = getattr(e, "num", 0)
        d = -1 if num == 4 else 1 if num == 5 else (-1 if e.delta > 0 else 1)
        self.chat.yview_scroll(d * 3, "units")
        return "break"

    def add_bubble(self, role, name, text=""):
        b = T.Bubble(self.chat, role, name, self.wheel, self.maxw())
        if text:
            b.append(text)
        self.chat.config(state="normal")
        start = self.chat.index("end-1c")
        self.chat.window_create("end", window=b, pady=2)
        self.chat.insert("end", "\n")
        self.chat.tag_add("right" if role == "user" else "left", start, "end-1c")
        self.chat.config(state="disabled")
        b.relayout(self.maxw())
        self.bubbles.append(b)
        if role == "ai" and text and self.from_cloud:
            self.mascot.cloud.say(text)
        self.chat.see("end")
        return b

    def append(self, text, tag=None):
        self.chat.config(state="normal")
        self.chat.insert("end", text, tag)
        self.chat.config(state="disabled")
        self.chat.see("end")

    def on_chat_resize(self, e=None):
        if self._cfg_after:
            self.root.after_cancel(self._cfg_after)
        self._cfg_after = self.root.after(120, self.relayout_all)

    def relayout_all(self):
        m = self.maxw()
        for b in self.bubbles:
            try:
                b.relayout(m)
            except tk.TclError:
                pass

    def clear_chat(self):
        for b in self.bubbles:
            try:
                b.destroy()
            except tk.TclError:
                pass
        self.bubbles.clear()
        self.cur_bubble = None
        self.chat.config(state="normal")
        self.chat.delete("1.0", "end")
        self.chat.config(state="disabled")

    def hide_bar(self):
        self.bar.stop()
        self.bar.pack_forget()

    def flush_tokens(self):
        if not self._tok or self.cur_bubble is None:
            self._tok = []
            return
        if self._tok and not self._spoke and any(k == "jawab" for k, _ in self._tok):
            self._spoke = True
            self.mascot_state("bicara")
        for kind, t in self._tok:
            if kind == "jawab" and self._last_kind == "pikir":
                self.cur_bubble.append("\n", "pikir")
            self._last_kind = kind
            self.cur_bubble.append(t, kind)
            if kind == "jawab" and self.from_cloud:
                self.mascot.cloud.feed(t)
        self._tok = []
        self.cur_bubble.relayout()
        self.chat.see("end")

    def poll(self):
        try:
            while True:
                kind, *a = self.q.get_nowait()
                if kind == "token":
                    self._tok.append((a[0], a[1]))
                    continue
                self.flush_tokens()
                if kind == "progress":
                    self.status_lbl.config(text=a[0])
                    if not self.bar.winfo_ismapped():
                        self.bar.pack(side="bottom", fill="x", padx=16, pady=(0, 4), after=self.status_lbl)
                    if a[1] is None:
                        self.bar.config(mode="indeterminate")
                        self.bar.start(15)
                    else:
                        self.bar.stop()
                        self.bar.config(mode="determinate", value=a[1] * 100)
                elif kind == "status":
                    self.status_lbl.config(text=a[0])
                elif kind == "net":
                    if self.asleep:
                        self.header.set_badge("💤 Tidur", C["text_secondary"])
                    elif a[0]:
                        self.header.set_badge("Online", C["status_online"])
                    else:
                        self.header.set_badge("Offline (terbatas)", WARN)
                elif kind == "ready":
                    self.hide_bar()
                    self.status_lbl.config(text="")
                    self.ready = True
                    self.greet()
                elif kind == "hidebar":
                    self.hide_bar()
                    self.status_lbl.config(text="")
                elif kind == "fatal":
                    if self.ringkas:
                        self.ringkas = False
                        self.show_chat()
                    self.hide_bar()
                    self.status_lbl.config(text="")
                    self.append(a[0] + "\n", "sys")
                    self.set_busy(False)
                    if self.from_cloud:
                        self.mascot.cloud.say(a[0])
                elif kind == "say":
                    if self.from_cloud and "Gagal" in a[0]:
                        self.mascot.cloud.feed(a[0])
                    self.append(a[0], a[1] if len(a) > 1 else None)
                elif kind == "alert":
                    self.append("\n⚠️ Peringatan keamanan:\n", "sys")
                    self.append(a[0] + "\n", "rep")
                    self.append("Ketik 'cek keamanan' untuk analisis lengkap.\n", "sys")
                    try:
                        if self.cfg.get("mode_sembunyi"):
                            continue
                        self.root.bell()
                        self.root.deiconify()
                        self.root.lift()
                    except tk.TclError:
                        pass
                elif kind == "ai_start":
                    self._last_kind = None
                    self.cur_bubble = self.add_bubble("ai", a[0])
                elif kind == "end":
                    self.status_lbl.config(text="")
                    self.set_busy(False)
                    if self.from_cloud:
                        self.mascot.cloud.finish()
        except queue.Empty:
            pass
        self.flush_tokens()
        self.root.after(50, self.poll)

    # ---------- maskot desktop ----------
    def start_mascot(self):
        try:
            if self.mascot is None:
                self.mascot = mascot.Mascot(self)
                self.ikon = sembunyi.Ikon(self)
            self.mascot_state(None)
            self.apply_sembunyi()
        except Exception as e:
            self.mascot = None
            self.show_chat()
            self.append(f"(Maskot tidak bisa dimuat: {e})\n", "sys")

    def mascot_state(self, state):
        """state=None -> pilih otomatis dari keadaan sekarang (tidur / diam)."""
        if self.mascot is None:
            return
        try:
            cloud = self.mascot.cloud
            auto = "tidur" if self.asleep else "bicara" if cloud.paging else "berpikir" if self.busy else "idle"
            self.mascot.set_state(state or auto)
        except Exception:
            pass

    def apply_mascot_settings(self, mode_berubah):
        try:
            if self.mascot is None:
                if self.cfg.get("maskot_tampil", True):
                    self.start_mascot()
                return
            if mode_berubah:
                self.mascot.rebuild()
            self.apply_sembunyi()
        except Exception as e:
            self.append(f"(Maskot bermasalah: {e})\n", "sys")

    def cek_panggilan(self):
        tanda = core.data_dir() / "tampilkan"
        if tanda.exists():
            tanda.unlink(missing_ok=True)
            self.set_sembunyi(False)
            self.show_chat()
        self.root.after(1000, self.cek_panggilan)

    def set_sembunyi(self, on):
        self.cfg["mode_sembunyi"] = bool(on)
        core.save_config(self.cfg)
        self.apply_sembunyi()

    def apply_sembunyi(self):
        if self.mascot is None:
            return
        dari_ikon = self.ikon.win.state() != "withdrawn"
        if self.cfg.get("mode_sembunyi"):
            self.mascot.hide()
            self.root.withdraw()
            self.ikon.show()
            return
        self.ikon.hide()
        self.mascot.cloud.win.attributes("-alpha", 0.9)
        sembunyi.lindungi(self.mascot.cloud.win, False)
        self._gaya_chat(False)
        if self.cfg.get("maskot_tampil", True):
            self.mascot.show()
        else:
            self.mascot.hide()
            if dari_ikon:
                self.show_chat()

    def _gaya_chat(self, hidden):
        r = self.root
        r.attributes("-alpha", 0.7 if hidden else 1.0)
        if sys.platform == "win32":
            r.attributes("-toolwindow", hidden)  # tanpa tombol taskbar
        sembunyi.lindungi(r, bool(hidden and self.cfg.get("anti_rekam")))

    def show_chat(self):
        r = self.root
        self._gaya_chat(bool(self.cfg.get("mode_sembunyi")))
        r.deiconify()
        if r.state() == "iconic":
            r.state("normal")
        r.lift()
        r.attributes("-topmost", True)
        r.after(250, lambda: r.attributes("-topmost", False))
        r.focus_force()
        self.entry.focus()

    def quit_now(self):
        self.on_close()

    def on_close_button(self):
        """Tombol X: bila maskot tampil, cukup sembunyikan chat (buka lagi lewat klik kanan maskot)."""
        if self.mascot is not None and (self.mascot.visible or self.cfg.get("mode_sembunyi")):
            self.root.withdraw()
        else:
            self.on_close()

    # ---------- setup & loop latar ----------
    def setup(self):
        try:
            if not core.find_ollama():
                if not core.online():
                    self.post("fatal", "Pemasangan pertama butuh internet. Sambungkan internet lalu buka ulang aplikasi.")
                    return
                core.install_ollama(lambda t, f: self.post("progress", t, f))
            self.post("progress", "Menyalakan mesin AI...", None)
            if not core.ensure_ollama():
                self.post("fatal", "Mesin AI gagal menyala. Coba buka ulang aplikasi.")
                return
            if not core.model_tersedia(self.cfg["model"]):
                if not core.online():
                    self.post("fatal", f"Model '{self.cfg['model']}' belum diunduh dan kamu sedang offline.")
                    return
                core.pull_model(self.cfg["model"], lambda t, f: self.post("progress", t, f))
            self.post("progress", "Memanaskan otak AI...", None)
            core.warmup(self.cfg)
            self.post("ready")
        except Exception as e:
            self.post("fatal", f"Terjadi kesalahan saat persiapan: {e}")

    def post(self, *item):
        self.q.put(item)

    def net_loop(self):
        while True:
            self.post("net", core.online())
            time.sleep(10)

    def monitor_loop(self):
        last = 0
        while True:
            time.sleep(5)
            if not self.cfg.get("pantau_keamanan") or self.asleep or not self.ready or self.busy:
                continue
            try:
                interval = max(1, int(self.cfg.get("interval_pantau_menit", 15))) * 60
            except (TypeError, ValueError):
                interval = 900
            if time.time() - last < interval:
                continue
            last = time.time()
            try:
                baru = security.quick_check()
            except Exception:
                continue
            if baru:
                self.post("alert", security.format_report(baru))

    def greet(self, bangun=False):
        nama = self.cfg.get("nama_pengguna")
        sapa = self.cfg["sapaan"] + (f", {nama}!" if nama else "!")
        if bangun:
            sapa = "Aku sudah bangun. " + sapa
        sambut, self.ringkas = self.ringkas and not bangun, False
        if sambut and self.mascot is None:
            self.start_mascot()
        lewat_awan = sambut and self.mascot is not None and not self.cfg.get("mode_sembunyi")
        if lewat_awan:
            self.from_cloud = True
        self.add_bubble("ai", self.cfg["nama_ai"], sapa)
        self.speak(sapa)
        if lewat_awan:
            self.mascot.cloud.show(focus=False)
        else:
            self.entry.focus()

    def speak(self, teks):
        if not self.cfg.get("suara"):
            return

        def run():
            try:
                import pyttsx3
                e = self._tts = pyttsx3.init()
                e.say(teks)
                e.runAndWait()
            except Exception:
                pass
        threading.Thread(target=run, daemon=True).start()

    # ---------- tidur / bangun / keluar ----------
    def go_sleep(self):
        self.asleep = True
        self.mascot_state(None)
        self.add_bubble("ai", self.cfg["nama_ai"], "Selamat tidur 💤 Aku istirahat dulu. Ketik 'bangun' kalau butuh aku lagi.")
        self.speak("Selamat tidur")
        self.header.set_badge("💤 Tidur", C["text_secondary"])
        threading.Thread(target=core.unload_model, args=(self.cfg,), daemon=True).start()

    def wake(self):
        self.asleep = False
        self.mascot_state(None)
        self.header.set_badge("memeriksa...", C["text_secondary"])
        threading.Thread(target=lambda: self.post("net", core.online()), daemon=True).start()
        self.greet(bangun=True)
        threading.Thread(target=core.warmup, args=(self.cfg,), daemon=True).start()

    def quit_app(self):
        self.add_bubble("ai", self.cfg["nama_ai"], "Sampai jumpa! 👋")
        self.speak("Sampai jumpa")
        self.root.after(1500, self.on_close)

    # ---------- otak ----------
    def on_brain(self, event=None):
        key = LABEL2KEY[self.brain_var.get()]
        if key != "lokal" and not self.cfg["api_keys"].get(key):
            messagebox.showinfo("Perlu API key", "Isi API key dulu di Pengaturan > Cloud.")
            self.brain_var.set(KEY2LABEL[self.cfg.get("otak", "lokal")])
            return
        self.cfg["otak"] = key
        core.save_config(self.cfg)

    # ---------- kirim pesan ----------
    def on_send_btn(self):
        self.stop_reply() if self.busy else self.send()

    def set_busy(self, b):
        self.busy = b
        self._spoke = False
        if b:
            self.send_btn.set("Berhenti ■", "danger")
        else:
            self.send_btn.set("Kirim", "primary")
        self.mascot_state("berpikir" if b else None)

    def p(self, ctl, *item):
        """Kirim update ke UI hanya jika proses ini belum dihentikan."""
        if not ctl.stop:
            self.post(*item)

    def ask_from_cloud(self, teks):
        if self.busy or not self.ready:
            self.mascot.cloud.label.config(text="Sebentar ya, aku masih sibuk atau bersiap...")
            return False
        self.from_cloud = True
        self.mascot.cloud.begin()
        self.kirim(teks)
        return True

    def stop_all(self):
        self.stop_reply()
        self.from_cloud = False
        if self._tts is not None:
            try:
                self._tts.stop()
            except Exception:
                pass
        if self.mascot is not None:
            self.mascot.cloud.stop()
        self.mascot_state(None)

    def send(self, event=None):
        teks = self.entry.get().strip()
        if not teks or self.busy or not self.ready:
            return
        self.entry.delete(0, "end")
        self.from_cloud = False
        if self.mascot is not None:
            self.mascot.cloud.stop()
        self.kirim(teks)

    def kirim(self, teks):
        self.add_bubble("user", "Kamu", teks)
        cfg = self.cfg

        if self.asleep:
            if core.cocok(teks, cfg["kata_bangun"]):
                self.wake()
            else:
                self.append("(sedang tidur 💤, ketik 'bangun' untuk membangunkan)\n", "sys")
                if self.from_cloud:
                    self.mascot.cloud.say("Aku sedang tidur 💤 Ketik 'bangun' untuk membangunkan.")
            return
        if core.cocok(teks, cfg["kata_matikan"]):
            return self.quit_app()
        if core.cocok(teks, cfg["kata_tidur"]):
            return self.go_sleep()
        if teks.lower().startswith("ingat:") and teks[6:].strip():
            core.tambah_skill("Ingatan", teks[6:].strip())
            self.add_bubble("ai", cfg["nama_ai"], "Oke, aku ingat itu. 🧠")
            return
        if RE_CEK.search(teks):
            return self.aksi_cek()

        layar = self.screen_var.get() or core.butuh_layar(teks)
        paksa = self.force_search.get()
        self.force_search.set(False)
        self.screen_var.set(False)
        self.set_busy(True)
        self.ctl = ctl = core.Kontrol()
        if layar:
            if cfg.get("otak") != "lokal" and not self.consent_screen:
                if not messagebox.askokcancel(
                        "Kirim layar ke cloud?",
                        f"Otak aktif: {KEY2LABEL[cfg['otak']]}. Tangkapan layarmu akan DIKIRIM ke server mereka.\n"
                        "Pastikan tidak ada password/data rahasia di layar. Lanjutkan?"):
                    self.set_busy(False)
                    return
                self.consent_screen = True
            self._hidden = self.root.state() != "normal"
            if not self._hidden:
                self.root.iconify()
            if self.mascot is not None:
                self.mascot.cloud.hide()
            self.root.after(500, lambda: self.grab_and_go(teks, paksa, ctl))
        else:
            threading.Thread(target=self.reply, args=(teks, paksa, None, ctl), daemon=True).start()

    def stop_reply(self):
        if not self.busy or self.ctl is None or self.ctl.stop:
            return
        self.ctl.batal()
        self._tok = []
        if self.cur_bubble is not None:
            self.cur_bubble.append("\n(dihentikan)" if self.cur_bubble.get_text() else "(dihentikan)", "pikir")
            self.cur_bubble.relayout()
            self.cur_bubble = None
        else:
            self.append("(dihentikan)\n", "sys")
        self.status_lbl.config(text="")
        self.hide_bar()
        self.set_busy(False)
        self.entry.focus()

    def grab_and_go(self, teks, paksa, ctl):
        img = None
        try:
            if not ctl.stop:
                img = core.ambil_layar()
        except Exception as e:
            self.append(f"(Gagal menangkap layar: {e})\n", "sys")
        if not (self.from_cloud and self._hidden):
            self.root.deiconify()
            self.root.lift()
        if self.from_cloud:
            self.mascot.cloud.show()
        if not ctl.stop:
            threading.Thread(target=self.reply, args=(teks, paksa, img, ctl), daemon=True).start()

    def reply(self, teks, paksa, img, ctl):
        cfg = self.cfg
        try:
            brain = cfg.get("otak", "lokal")
            mode_online = core.online()
            if brain != "lokal" and not mode_online:
                self.p(ctl, "say", "(Offline, jadi aku pakai otak lokal dulu)\n", "sys")
                brain = "lokal"
            opsi = core.opsi_mode(cfg)
            imgs = [img] if img else None
            konteks = ""
            if imgs:
                self.p(ctl, "say", "(melihat layar...)\n", "sys")
            if brain == "lokal":
                model = core.pilih_model(cfg, imgs)
                if not core.model_tersedia(model):
                    if not mode_online:
                        raise RuntimeError(f"Model '{model}' belum diunduh dan kamu offline.")
                    core.pull_model(model, lambda t, f: self.p(ctl, "progress", t, f))
                    self.p(ctl, "hidebar")
            if not imgs and mode_online and (paksa or cfg.get("cari_otomatis")):
                self.p(ctl, "status", "Mengecek perlu cari atau tidak...")
                query = core.cari_query(teks, cfg, opsi, paksa)
                if query and not ctl.stop:
                    self.p(ctl, "status", f"Mencari di internet: {query}")
                    hasil = core.cari_web(query, cfg.get("jumlah_hasil_cari", 4))
                    if hasil:
                        konteks = f"\n\nHasil pencarian web untuk '{query}':\n{core.format_hasil(hasil)}"
            if ctl.stop:
                return
            msgs = ([{"role": "system", "content": core.system_prompt(cfg, mode_online, bool(imgs))}]
                    + core.potong_riwayat(self.history, opsi["riwayat"])
                    + [{"role": "user", "content": teks + konteks}])
            mikir = brain == "lokal" and not imgs and (opsi["think"] or core.model_berpikir(core.pilih_model(cfg)))
            self.p(ctl, "status", "Berpikir..." if mikir else "Menjawab...")
            penuh = self.generate(msgs, brain, imgs, ctl)
            if ctl.stop:
                return
            tag = "(sambil melihat layar) " if imgs else ""
            self.history += [{"role": "user", "content": tag + teks}, {"role": "assistant", "content": penuh}]
            core.save_memory(self.history)
            self.speak(penuh)
        except Exception as e:
            self.p(ctl, "say", f"\n[Gagal menjawab: {e}]\n", "sys")
        self.p(ctl, "end")

    def generate(self, msgs, brain, imgs=None, ctl=None):
        ctl = ctl or core.Kontrol()
        nama = self.cfg["nama_ai"] + ("" if brain == "lokal" else f" ({KEY2LABEL[brain]})")
        self.p(ctl, "ai_start", nama)
        show_think = self.cfg.get("tampilkan_pikiran") and core.opsi_mode(self.cfg)["think"]
        penuh = ""
        for jenis, potong in core.stream_reply(msgs, self.cfg, brain, imgs, ctl):
            if ctl.stop:
                break
            if jenis == "pikir" and not show_think:
                continue
            if jenis == "jawab":
                penuh += potong
            self.p(ctl, "token", jenis, potong)
        return penuh

    # ---------- keamanan ----------
    def menu_keamanan(self):
        m = tk.Menu(self.root, tearoff=0, bg=C["bg_surface"], fg=C["text_primary"], activebackground=C["accent_primary"],
                    activeforeground="#07101f", bd=0, relief="flat", font=(FONT, 9))
        m.add_command(label="Periksa laptop sekarang", command=self.aksi_cek)
        m.add_command(label="Scan virus Defender (Quick Scan)", command=self.aksi_defender)
        m.add_command(label="Saran meningkatkan keamanan",
                      command=lambda: self.append("\n" + security.CHECKLIST + "\n", "rep"))
        m.tk_popup(*self.header.button_pos("sec"))

    def aksi_cek(self):
        if self.busy or self.asleep:
            return
        self.set_busy(True)
        self.ctl = ctl = core.Kontrol()
        threading.Thread(target=self.run_cek, args=(ctl,), daemon=True).start()

    def run_cek(self, ctl):
        try:
            self.p(ctl, "status", "Memeriksa laptop (sekitar 30 detik)...")
            laporan = security.format_report(security.full_check())
            if ctl.stop:
                return
            self.p(ctl, "say", "\n🛡️ Hasil pemeriksaan keamanan:\n", "sys")
            self.p(ctl, "say", laporan + "\n", "rep")
            prompt = ("Berikut hasil pemeriksaan keamanan laptop pengguna. Jelaskan dengan bahasa sederhana: apa yang "
                      "sudah aman, apa yang perlu diperhatikan, dan langkah konkret berurutan prioritas. Jangan "
                      "mengarang temuan di luar laporan. Beri tahu juga bila temuan 'perlu dicek' kemungkinan besar "
                      f"normal.\n\n{laporan}")
            msgs = [{"role": "system", "content": core.system_prompt(self.cfg, core.online())},
                    {"role": "user", "content": prompt}]
            self.p(ctl, "status", "Menganalisis hasil (diproses di laptop, tidak dikirim ke internet)...")
            self.generate(msgs, "lokal", None, ctl)  # data keamanan selalu dianalisis lokal
        except Exception as e:
            self.p(ctl, "say", f"[Pemeriksaan gagal: {e}]\n", "sys")
        self.p(ctl, "end")

    def aksi_defender(self):
        if self.busy or self.asleep:
            return
        self.set_busy(True)
        self.ctl = ctl = core.Kontrol()

        def run():
            self.p(ctl, "status", "Windows Defender sedang memindai (bisa beberapa menit)...")
            try:
                hasil = security.scan_defender()
                self.p(ctl, "say", "\n🛡️ " + hasil + "\n", "sys")
            except Exception as e:
                self.p(ctl, "say", f"[Scan gagal: {e}]\n", "sys")
            self.p(ctl, "end")
        threading.Thread(target=run, daemon=True).start()

    # ---------- pengaturan ----------
    def reset_memory(self):
        if messagebox.askyesno("Hapus ingatan", "Hapus semua riwayat percakapan?"):
            self.history.clear()
            core.save_memory(self.history)
            self.clear_chat()
            self.greet()

    def open_settings(self):
        c = self.cfg
        w = tk.Toplevel(self.root)
        w.title(f"Pengaturan — {c['nama_ai']}")
        L, atas, R, bawah = mascot.work_area(self.root)
        tinggi = min(720, bawah - atas - 50)
        w.geometry(f"640x{tinggi}+{L + max(0, (R - L - 640) // 2)}+{atas}")
        w.minsize(560, min(420, tinggi))
        w.configure(bg=C["bg_main"])
        w.transient(self.root)
        T.set_icon(w)
        T.dark_titlebar(w)
        if c.get("mode_sembunyi") and c.get("anti_rekam"):
            sembunyi.lindungi(w)
        footer = tk.Frame(w, bg=C["bg_main"])
        footer.pack(side="bottom", fill="x", pady=(2, 10))  # dipasang dulu agar tidak terpotong

        top = tk.Frame(w, bg=C["bg_main"])
        top.pack(fill="x", padx=14, pady=(12, 0))
        if T.HAS_PIL:
            try:
                w._logo = T.ImageTk.PhotoImage(T.Image.open(T.asset("logo_png")).resize((26, 26), T.Image.Resampling.LANCZOS))
                tk.Label(top, image=w._logo, bg=C["bg_main"], bd=0).pack(side="left", padx=(0, 8))
            except Exception:
                pass
        tk.Label(top, text=f"Pengaturan {c['nama_ai']}", bg=C["bg_main"], fg=C["text_primary"],
                 font=(FONT, 11, "bold")).pack(side="left")

        nb = ttk.Notebook(w, style="Hoshicorn.TNotebook")
        nb.pack(fill="both", expand=True, padx=12, pady=(10, 6))

        pages = {}

        def gulir(e):
            cv = pages.get(nb.select())
            if cv and e.widget.winfo_class() != "Text" and cv.bbox("all")[3] > cv.winfo_height():
                cv.yview_scroll(-1 if e.delta > 0 else 1, "units")
        w.bind("<MouseWheel>", gulir)

        def tab(name):
            box = tk.Frame(nb, bg=C["bg_surface"])
            nb.add(box, text=name)
            cv = tk.Canvas(box, bg=C["bg_surface"], highlightthickness=0, height=1)
            sb = ttk.Scrollbar(box, orient="vertical", command=cv.yview, style="Hoshicorn.Vertical.TScrollbar")
            sb.pack(side="right", fill="y")
            cv.pack(side="left", fill="both", expand=True)
            cv.configure(yscrollcommand=sb.set)
            f = tk.Frame(cv, bg=C["bg_surface"], padx=14, pady=10, highlightbackground=C["border"], highlightthickness=1)
            item = cv.create_window(0, 0, window=f, anchor="nw")
            f.bind("<Configure>", lambda e: cv.configure(scrollregion=(0, 0, e.width, e.height)))
            cv.bind("<Configure>", lambda e: cv.itemconfigure(item, width=e.width))
            pages[str(box)] = cv
            return f

        def lbl(p, t, muted=False):
            tk.Label(p, text=t, bg=C["bg_surface"], fg=C["text_secondary"], anchor="w", justify="left", wraplength=540,
                     font=(FONT, 9)).pack(fill="x", pady=(8, 2))

        def ent(p, val, show=""):
            e = tk.Entry(p, bg=C["bg_input"], fg=C["text_primary"], insertbackground=C["accent_ice"], relief="flat",
                         font=(FONT, 10), highlightbackground=C["border"], highlightcolor=C["accent_primary"],
                         highlightthickness=1, show=show)
            e.insert(0, val)
            e.pack(fill="x", ipady=5)
            return e

        def chk(p, text, var):
            tk.Checkbutton(p, text=text, variable=var, bg=C["bg_surface"], fg=C["text_primary"], selectcolor=C["bg_input"],
                           activebackground=C["bg_surface"], activeforeground=C["accent_ice"], anchor="w",
                           font=(FONT, 9), bd=0, highlightthickness=0).pack(fill="x", pady=1)

        def combo(p, values, val, state="readonly"):
            cb = ttk.Combobox(p, values=values, state=state, style="Hoshicorn.TCombobox")
            cb.set(val)
            cb.pack(fill="x")
            return cb

        def textbox(p, h, val=""):
            t = tk.Text(p, height=h, wrap="word", bg=C["bg_input"], fg=C["text_primary"], relief="flat", font=(FONT, 9),
                        insertbackground=C["accent_ice"], highlightbackground=C["border"], highlightcolor=C["accent_primary"],
                        highlightthickness=1, padx=6, pady=4)
            t.insert("1.0", val)
            t.pack(fill="x")
            return t

        # --- Umum
        t = tab("Umum")
        lbl(t, "Nama AI"); nama_ai = ent(t, c["nama_ai"])
        lbl(t, "Namamu"); nama_user = ent(t, c.get("nama_pengguna", ""))
        lbl(t, "Kalimat sapaan saat menyala"); sapaan = ent(t, c["sapaan"])
        lbl(t, "Kepribadian AI"); persona = textbox(t, 4, c["persona"])
        lbl(t, "Kata untuk menidurkan AI (pisahkan koma)"); k_tidur = ent(t, ", ".join(c["kata_tidur"]))
        lbl(t, "Kata untuk membangunkan AI"); k_bangun = ent(t, ", ".join(c["kata_bangun"]))
        lbl(t, "Kata untuk menutup aplikasi sepenuhnya"); k_mati = ent(t, ", ".join(c["kata_matikan"]))
        v_suara = tk.BooleanVar(value=c.get("suara", False))
        tk.Frame(t, bg=C["bg_surface"], height=6).pack()
        chk(t, "Suara AI (membaca jawaban)", v_suara)
        v_maskot = tk.BooleanVar(value=c.get("maskot_tampil", True))
        chk(t, "Tampilkan maskot di desktop", v_maskot)
        v_ringkas = tk.BooleanVar(value=c.get("mulai_ringkas", True))
        chk(t, "Saat laptop menyala: hanya maskot + pop up sambutan", v_ringkas)
        v_sembunyi = tk.BooleanVar(value=c.get("mode_sembunyi", False))
        chk(t, "Mode sembunyi (hanya ikon kecil)", v_sembunyi)
        v_rekam = tk.BooleanVar(value=c.get("anti_rekam", False))
        chk(t, "Saat sembunyi, jangan ikut rekaman/screenshot (percobaan)", v_rekam)
        lbl(t, "Mode tampilan maskot: halus (tepi mulus) atau kompatibel (jika maskot tidak muncul / berkedip)")
        m_mode = combo(t, ["halus", "kompatibel"], c.get("maskot_mode", "halus"))

        # --- Otak
        t = tab("Otak")
        lbl(t, "Mode respons: cepat = singkat & santai | seimbang = bawaan | pintar = berpikir panjang (paling lambat)")
        mode = combo(t, ["cepat", "seimbang", "pintar"], c.get("mode_respons", "seimbang"))
        lbl(t, "Model lokal untuk ngobrol (mis. qwen3:1.7b = cepat, qwen3:4b-instruct, qwen3:8b = pintar)")
        model = combo(t, core.daftar_model(), c["model"], state="normal")
        lbl(t, "Model lokal untuk mode 'pintar' / berpikir (mis. qwen3:4b-thinking). Kosongkan untuk memakai model di atas")
        pintar = ent(t, c.get("model_pintar", ""))
        lbl(t, "Model lokal untuk melihat layar (harus mendukung gambar: gemma3:4b, qwen2.5vl:3b)")
        visi = ent(t, c.get("model_visi", "gemma3:4b"))
        v_pikir = tk.BooleanVar(value=c.get("tampilkan_pikiran", False))
        v_cari = tk.BooleanVar(value=c.get("cari_otomatis", True))
        tk.Frame(t, bg=C["bg_surface"], height=8).pack()
        chk(t, "Tampilkan proses berpikir (hanya mode 'pintar')", v_pikir)
        chk(t, "Cari internet otomatis saat perlu", v_cari)

        # --- Cloud
        t = tab("Cloud")
        lbl(t, "Sambungkan ke AI di internet. API key dari akun developer masing-masing (bukan langganan chat biasa), "
               "biaya per pemakaian. Pesan (dan tangkapan layar jika dipakai) dikirim ke server mereka. Key disimpan "
               "lokal di laptop ini.")
        keys, models = {}, {}
        for k, nm in (("claude", "Claude (Anthropic)"), ("chatgpt", "ChatGPT (OpenAI)"), ("gemini", "Gemini (Google)")):
            lbl(t, f"{nm}: API key")
            keys[k] = ent(t, c["api_keys"].get(k, ""), show="•")
            lbl(t, f"{nm}: nama model")
            models[k] = ent(t, c["model_cloud"].get(k, ""))

        # --- Keamanan
        t = tab("Keamanan")
        v_pantau = tk.BooleanVar(value=c.get("pantau_keamanan", False))
        lbl(t, "Pemantau latar belakang memeriksa proses, jaringan, startup, dan Defender secara berkala, lalu memberi "
               "peringatan hanya jika ada temuan baru. Ia hanya membaca, tidak mengubah apa pun.")
        chk(t, "Aktifkan pemantau keamanan otomatis", v_pantau)
        lbl(t, "Periksa setiap berapa menit"); interval = ent(t, str(c.get("interval_pantau_menit", 15)))
        tk.Frame(t, bg=C["bg_surface"], height=10).pack()
        T.RButton(t, "Periksa laptop sekarang", lambda: (w.destroy(), self.aksi_cek())).pack(anchor="w")

        # --- Skill
        t = tab("Skill")
        lbl(t, "Skill = pengetahuan/aturan tambahan yang selalu diingat AI. Contoh: 'Kalau aku tanya coding, jawab dengan "
               "contoh Python'. Kamu juga bisa mengetik 'ingat: ...' langsung di chat.")
        lb = tk.Listbox(t, height=6, bg=C["bg_input"], fg=C["text_primary"], relief="flat", selectbackground=C["accent_primary"],
                        selectforeground="#07101f", exportselection=False, highlightbackground=C["border"],
                        highlightthickness=1, font=(FONT, 9), activestyle="none")
        lb.pack(fill="x", pady=(4, 4))
        skills = core.load_skills()

        def refresh():
            lb.delete(0, "end")
            for s in skills:
                lb.insert("end", f"{s['nama']}: {s['isi'][:80]}")
        refresh()
        lbl(t, "Nama skill"); s_nama = ent(t, "")
        lbl(t, "Isi / instruksi"); s_isi = textbox(t, 3)

        def tambah():
            n, i = s_nama.get().strip(), s_isi.get("1.0", "end").strip()
            if n and i:
                skills.append({"nama": n, "isi": i})
                core.save_skills(skills)
                s_nama.delete(0, "end"); s_isi.delete("1.0", "end"); refresh()

        def hapus():
            for idx in reversed(lb.curselection()):
                skills.pop(idx)
            core.save_skills(skills); refresh()
        row = tk.Frame(t, bg=C["bg_surface"]); row.pack(anchor="w", pady=10)
        T.RButton(row, "Tambah", tambah, kind="primary").pack(side="left", padx=(0, 8))
        T.RButton(row, "Hapus terpilih", hapus).pack(side="left")

        def simpan():
            baru = model.get().strip() or c["model"]
            ganti = baru != c["model"]
            try:
                iv = max(1, int(interval.get()))
            except ValueError:
                iv = 15
            mode_lama = c.get("maskot_mode", "halus")
            c.update(maskot_tampil=v_maskot.get(), maskot_mode=m_mode.get(),
                     mulai_ringkas=v_ringkas.get(), mode_sembunyi=v_sembunyi.get(),
                     anti_rekam=v_rekam.get())
            c.update(nama_ai=nama_ai.get().strip() or "Hoshicorn", nama_pengguna=nama_user.get().strip(),
                     sapaan=sapaan.get().strip() or "Selamat datang kembali", persona=persona.get("1.0", "end").strip(),
                     kata_tidur=csv(k_tidur.get(), c["kata_tidur"]), kata_bangun=csv(k_bangun.get(), c["kata_bangun"]),
                     kata_matikan=csv(k_mati.get(), c["kata_matikan"]), suara=v_suara.get(),
                     mode_respons=mode.get(), model=baru, model_pintar=pintar.get().strip(),
                     model_visi=visi.get().strip() or "gemma3:4b", tampilkan_pikiran=v_pikir.get(),
                     cari_otomatis=v_cari.get(), pantau_keamanan=v_pantau.get(), interval_pantau_menit=iv)
            for k in keys:
                c["api_keys"][k] = keys[k].get().strip()
                c["model_cloud"][k] = models[k].get().strip() or c["model_cloud"][k]
            core.save_config(c)
            self.header.set_title(c["nama_ai"])
            self.root.title(c["nama_ai"])
            self.entry.set_placeholder(f"Ketik pesan untuk {c['nama_ai']}...")
            w.destroy()
            self.apply_mascot_settings(c["maskot_mode"] != mode_lama)
            if ganti and not core.model_tersedia(baru):
                self.ready = False
                threading.Thread(target=self.setup_model, daemon=True).start()

        tombol = tk.Frame(footer, bg=C["bg_main"])
        tombol.pack()
        T.RButton(tombol, "Simpan", simpan, kind="primary", padx=26, pady=9).pack(side="left", padx=6)
        T.RButton(tombol, "Batal", w.destroy, kind="primary", padx=26, pady=9).pack(side="left", padx=6)

    def setup_model(self):
        try:
            if not core.online():
                self.post("fatal", "Model baru perlu diunduh, tapi kamu sedang offline.")
                self.ready = True
                return
            core.pull_model(self.cfg["model"], lambda t, f: self.post("progress", t, f))
            self.ready = True
            self.post("hidebar")
            self.post("say", "(model baru siap dipakai)\n", "sys")
        except Exception as e:
            self.post("fatal", f"Gagal mengunduh model: {e}")
            self.ready = True

    def on_close(self):
        core.save_config(self.cfg)
        try:
            core.unload_model(self.cfg)
        except Exception:
            pass
        try:
            if self.mascot is not None:
                self.mascot.destroy()
        except Exception:
            pass
        self.root.destroy()


def single_instance():
    """Cegah aplikasi terbuka dobel (mis. autostart + klik manual). Juga dipakai installer untuk deteksi."""
    global _mutex
    if sys.platform != "win32":
        return True
    import ctypes
    _mutex = ctypes.windll.kernel32.CreateMutexW(None, False, "AILokalMutex")
    return ctypes.windll.kernel32.GetLastError() != 183


def main():
    if not single_instance():
        if "--startup" not in sys.argv:
            (core.data_dir() / "tampilkan").touch()
        return
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Hoshicorn.AILokal")
        except Exception:
            pass
    root = tk.Tk()
    App(root, startup="--startup" in sys.argv)
    root.mainloop()


if __name__ == "__main__":
    main()
