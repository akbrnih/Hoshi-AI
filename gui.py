"""Jendela chat AI Lokal v1.1 (tkinter)."""
import queue
import re
import sys
import threading
import time
import tkinter as tk
from tkinter import ttk, scrolledtext, messagebox

import core
import security

BG, PANEL, FG, ACCENT, MUTED = "#1e1f26", "#2a2c36", "#e8e8ee", "#6c8cff", "#8a8d9b"
FONT = ("Segoe UI", 11)
BRAINS = [("lokal", "Lokal (Ollama)"), ("claude", "Claude"), ("gemini", "Gemini"), ("chatgpt", "ChatGPT")]
KEY2LABEL = dict(BRAINS)
LABEL2KEY = {l: k for k, l in BRAINS}
RE_CEK = re.compile(r"\b(cek|periksa|scan|pindai)\b.*\b(keamanan|laptop|komputer|virus|malware)\b|\bada virus\b", re.I)
_mutex = None


def csv(s, fallback):
    v = [x.strip().lower() for x in s.split(",") if x.strip()]
    return v or fallback


class App:
    def __init__(self, root):
        self.root = root
        self.cfg = core.load_config()
        self.history = core.load_memory()
        self.q = queue.Queue()
        self.ready = False
        self.busy = False
        self.asleep = False
        self.consent_screen = False
        self._last_kind = None
        self.ctl = None

        root.title("AI Lokal")
        root.geometry("820x660")
        root.minsize(600, 440)
        root.configure(bg=BG)
        self.style()

        top = tk.Frame(root, bg=PANEL)
        top.pack(fill="x")
        self.title_lbl = tk.Label(top, text=self.cfg["nama_ai"], bg=PANEL, fg=FG, font=("Segoe UI", 14, "bold"))
        self.title_lbl.pack(side="left", padx=12, pady=8)
        self.net_lbl = tk.Label(top, text="● memeriksa...", bg=PANEL, fg=MUTED, font=("Segoe UI", 10))
        self.net_lbl.pack(side="left", padx=6)
        self.brain_var = tk.StringVar(value=KEY2LABEL.get(self.cfg.get("otak", "lokal"), "Lokal (Ollama)"))
        cb = ttk.Combobox(top, textvariable=self.brain_var, values=[l for _, l in BRAINS], state="readonly", width=14)
        cb.pack(side="left", padx=8)
        cb.bind("<<ComboboxSelected>>", self.on_brain)
        for text, cmd in (("Pengaturan", self.open_settings), ("Hapus ingatan", self.reset_memory),
                          ("Keamanan ▾", self.menu_keamanan)):
            b = tk.Button(top, text=text, command=cmd, bg=BG, fg=FG, relief="flat", padx=10)
            b.pack(side="right", padx=(0, 6), pady=6)
            if text.startswith("Keamanan"):
                self.sec_btn = b

        self.chat = scrolledtext.ScrolledText(root, wrap="word", bg=BG, fg=FG, font=FONT, relief="flat",
                                              padx=14, pady=10, state="disabled", insertbackground=FG)
        self.chat.pack(fill="both", expand=True)
        self.chat.tag_config("ai_name", foreground=ACCENT, font=("Segoe UI", 11, "bold"))
        self.chat.tag_config("user_name", foreground="#7fd48a", font=("Segoe UI", 11, "bold"))
        self.chat.tag_config("think", foreground=MUTED, font=("Segoe UI", 10, "italic"))
        self.chat.tag_config("sys", foreground="#e0b050", font=("Segoe UI", 10))
        self.chat.tag_config("rep", foreground=FG, font=("Consolas", 10), background=PANEL)

        self.status_lbl = tk.Label(root, text="", bg=BG, fg=MUTED, font=("Segoe UI", 10), anchor="w")
        self.status_lbl.pack(fill="x", padx=14)
        self.bar = ttk.Progressbar(root, mode="determinate", maximum=100)

        bottom = tk.Frame(root, bg=BG)
        bottom.pack(fill="x", padx=10, pady=10)
        self.entry = tk.Entry(bottom, bg=PANEL, fg=FG, font=FONT, relief="flat", insertbackground=FG)
        self.entry.pack(side="left", fill="x", expand=True, ipady=8, padx=(0, 8))
        self.entry.bind("<Return>", self.send)
        self.force_search = tk.BooleanVar(value=False)
        self.screen_var = tk.BooleanVar(value=False)
        for text, var in (("Cari web", self.force_search), ("Lihat layar", self.screen_var)):
            tk.Checkbutton(bottom, text=text, variable=var, bg=BG, fg=FG, selectcolor=PANEL, activebackground=BG,
                           activeforeground=FG).pack(side="left", padx=3)
        self.send_btn = tk.Button(bottom, text="Kirim", command=self.on_send_btn, bg=ACCENT, fg="white",
                                  relief="flat", padx=16, pady=6, width=9)
        self.send_btn.pack(side="left", padx=(4, 0))
        root.bind("<Escape>", lambda e: self.stop_reply())

        root.protocol("WM_DELETE_WINDOW", self.on_close)
        root.after(100, self.poll)
        threading.Thread(target=self.setup, daemon=True).start()
        threading.Thread(target=self.net_loop, daemon=True).start()
        threading.Thread(target=self.monitor_loop, daemon=True).start()

    def style(self):
        s = ttk.Style()
        try:
            s.theme_use("clam")
        except tk.TclError:
            pass
        s.configure("TNotebook", background=BG, borderwidth=0)
        s.configure("TNotebook.Tab", background=PANEL, foreground=FG, padding=(12, 6))
        s.map("TNotebook.Tab", background=[("selected", ACCENT)], foreground=[("selected", "white")])
        s.configure("TCombobox", fieldbackground=PANEL, background=PANEL, foreground=FG, arrowcolor=FG)
        s.map("TCombobox", fieldbackground=[("readonly", PANEL)], foreground=[("readonly", FG)])
        s.configure("Horizontal.TProgressbar", troughcolor=PANEL, background=ACCENT, borderwidth=0)

    # ---------- util UI ----------
    def post(self, *item):
        self.q.put(item)

    def append(self, text, tag=None):
        self.chat.config(state="normal")
        self.chat.insert("end", text, tag)
        self.chat.config(state="disabled")
        self.chat.see("end")

    def hide_bar(self):
        self.bar.stop()
        self.bar.pack_forget()

    def poll(self):
        try:
            while True:
                kind, *a = self.q.get_nowait()
                if kind == "progress":
                    self.status_lbl.config(text=a[0])
                    if not self.bar.winfo_ismapped():
                        self.bar.pack(fill="x", padx=14, pady=(0, 4), before=self.entry.master)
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
                        self.net_lbl.config(text="💤 Tidur", fg=MUTED)
                    else:
                        self.net_lbl.config(text="● Online" if a[0] else "● Offline (fitur terbatas)",
                                            fg="#7fd48a" if a[0] else "#e0b050")
                elif kind == "ready":
                    self.hide_bar()
                    self.status_lbl.config(text="")
                    self.ready = True
                    self.greet()
                elif kind == "hidebar":
                    self.hide_bar()
                    self.status_lbl.config(text="")
                elif kind == "fatal":
                    self.hide_bar()
                    self.status_lbl.config(text="")
                    self.append(a[0] + "\n", "sys")
                    self.set_busy(False)
                elif kind == "say":
                    self.append(a[0], a[1] if len(a) > 1 else None)
                elif kind == "alert":
                    self.append("\n⚠️ Peringatan keamanan:\n", "sys")
                    self.append(a[0] + "\n", "rep")
                    self.append("Ketik 'cek keamanan' untuk analisis lengkap.\n", "sys")
                    self.root.bell()
                    try:
                        self.root.deiconify()
                        self.root.lift()
                    except tk.TclError:
                        pass
                elif kind == "ai_start":
                    self._last_kind = None
                    self.append(f"\n{a[0]}: ", "ai_name")
                elif kind == "token":
                    if a[0] == "jawab" and self._last_kind == "pikir":
                        self.append("\n")
                    self._last_kind = a[0]
                    self.append(a[1], "think" if a[0] == "pikir" else None)
                elif kind == "end":
                    self.append("\n")
                    self.status_lbl.config(text="")
                    self.set_busy(False)
        except queue.Empty:
            pass
        self.root.after(50, self.poll)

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
        self.append(f"{self.cfg['nama_ai']}: ", "ai_name")
        self.append(sapa + "\n")
        self.speak(sapa)
        self.entry.focus()

    def speak(self, teks):
        if not self.cfg.get("suara"):
            return

        def run():
            try:
                import pyttsx3
                e = pyttsx3.init()
                e.say(teks)
                e.runAndWait()
            except Exception:
                pass
        threading.Thread(target=run, daemon=True).start()

    # ---------- tidur / bangun / keluar ----------
    def go_sleep(self):
        self.asleep = True
        pesan = "Selamat tidur 💤 Aku istirahat dulu. Ketik 'bangun' kalau butuh aku lagi."
        self.append(f"\n{self.cfg['nama_ai']}: ", "ai_name")
        self.append(pesan + "\n")
        self.speak("Selamat tidur")
        self.net_lbl.config(text="💤 Tidur", fg=MUTED)
        threading.Thread(target=core.unload_model, args=(self.cfg,), daemon=True).start()

    def wake(self):
        self.asleep = False
        self.net_lbl.config(text="● memeriksa...", fg=MUTED)
        self.greet(bangun=True)
        threading.Thread(target=core.warmup, args=(self.cfg,), daemon=True).start()

    def quit_app(self):
        self.append(f"\n{self.cfg['nama_ai']}: ", "ai_name")
        self.append("Sampai jumpa! 👋\n")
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
    def send(self, event=None):
        teks = self.entry.get().strip()
        if not teks or self.busy or not self.ready:
            return
        self.entry.delete(0, "end")
        self.append("\nKamu: ", "user_name")
        self.append(teks + "\n")
        cfg = self.cfg

        if self.asleep:
            if core.cocok(teks, cfg["kata_bangun"]):
                self.wake()
            else:
                self.append("(sedang tidur 💤, ketik 'bangun' untuk membangunkan)\n", "sys")
            return
        if core.cocok(teks, cfg["kata_matikan"]):
            return self.quit_app()
        if core.cocok(teks, cfg["kata_tidur"]):
            return self.go_sleep()
        low = teks.lower()
        if low.startswith("ingat:") and teks[6:].strip():
            core.tambah_skill("Ingatan", teks[6:].strip())
            self.append(f"{cfg['nama_ai']}: Oke, aku ingat itu. 🧠\n", "ai_name")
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
            self.root.iconify()
            self.root.after(500, lambda: self.grab_and_go(teks, paksa, ctl))
        else:
            threading.Thread(target=self.reply, args=(teks, paksa, None, ctl), daemon=True).start()

    def on_send_btn(self):
        self.stop_reply() if self.busy else self.send()

    def set_busy(self, b):
        self.busy = b
        if b:
            self.send_btn.config(text="Berhenti ■", bg="#d9534f")
        else:
            self.send_btn.config(text="Kirim", bg=ACCENT)

    def p(self, ctl, *item):
        """Kirim update ke UI hanya jika proses ini belum dihentikan."""
        if not ctl.stop:
            self.post(*item)

    def stop_reply(self):
        if not self.busy or self.ctl is None or self.ctl.stop:
            return
        self.ctl.batal()
        self.append("\n(dihentikan)\n", "sys")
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
        self.root.deiconify()
        self.root.lift()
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
            self.p(ctl, "say", f"\n[Gagal menjawab: {e}]", "sys")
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
        m = tk.Menu(self.root, tearoff=0, bg=PANEL, fg=FG, activebackground=ACCENT)
        m.add_command(label="Periksa laptop sekarang", command=self.aksi_cek)
        m.add_command(label="Scan virus Defender (Quick Scan)", command=self.aksi_defender)
        m.add_command(label="Saran meningkatkan keamanan", command=lambda: self.append("\n" + security.CHECKLIST + "\n", "rep"))
        m.tk_popup(self.sec_btn.winfo_rootx(), self.sec_btn.winfo_rooty() + self.sec_btn.winfo_height())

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
            self.append("\n(riwayat percakapan dihapus)\n", "sys")

    def open_settings(self):
        w = tk.Toplevel(self.root)
        w.title("Pengaturan")
        w.configure(bg=BG)
        w.geometry("580x660")
        w.transient(self.root)
        nb = ttk.Notebook(w)
        nb.pack(fill="both", expand=True, padx=8, pady=(8, 0))

        def tab(name):
            f = tk.Frame(nb, bg=BG)
            nb.add(f, text=name)
            return f

        def lbl(p, t, muted=False):
            tk.Label(p, text=t, bg=BG, fg=MUTED if muted else FG, anchor="w", justify="left",
                     wraplength=520).pack(fill="x", padx=12, pady=(10, 2))

        def ent(p, val, show=""):
            e = tk.Entry(p, bg=PANEL, fg=FG, relief="flat", insertbackground=FG, show=show)
            e.insert(0, val)
            e.pack(fill="x", padx=12, ipady=5)
            return e

        def chk(p, text, var):
            tk.Checkbutton(p, text=text, variable=var, bg=BG, fg=FG, selectcolor=PANEL, activebackground=BG,
                           activeforeground=FG, anchor="w").pack(fill="x", padx=12, pady=1)

        c = self.cfg
        # --- Umum
        t = tab("Umum")
        lbl(t, "Nama AI"); nama_ai = ent(t, c["nama_ai"])
        lbl(t, "Namamu"); nama_user = ent(t, c.get("nama_pengguna", ""))
        lbl(t, "Kalimat sapaan saat menyala"); sapaan = ent(t, c["sapaan"])
        lbl(t, "Kepribadian AI")
        persona = tk.Text(t, height=6, wrap="word", bg=PANEL, fg=FG, relief="flat", insertbackground=FG)
        persona.insert("1.0", c["persona"]); persona.pack(fill="x", padx=12)
        lbl(t, "Kata untuk menidurkan AI (pisahkan koma)"); k_tidur = ent(t, ", ".join(c["kata_tidur"]))
        lbl(t, "Kata untuk membangunkan AI"); k_bangun = ent(t, ", ".join(c["kata_bangun"]))
        lbl(t, "Kata untuk menutup aplikasi sepenuhnya"); k_mati = ent(t, ", ".join(c["kata_matikan"]))
        v_suara = tk.BooleanVar(value=c.get("suara", False))
        chk(t, "Suara AI (membaca jawaban)", v_suara)

        # --- Otak
        t = tab("Otak")
        lbl(t, "Mode respons: cepat = ngobrol santai & singkat | seimbang = bawaan | "
               "pintar = berpikir panjang (paling lambat)")
        mode = ttk.Combobox(t, values=["cepat", "seimbang", "pintar"], state="readonly")
        mode.set(c.get("mode_respons", "seimbang")); mode.pack(fill="x", padx=12)
        lbl(t, "Model lokal untuk ngobrol (contoh: qwen3:1.7b = cepat, qwen3:4b, qwen3:8b = pintar)")
        model = ttk.Combobox(t, values=core.daftar_model()); model.set(c["model"]); model.pack(fill="x", padx=12)
        lbl(t, "Model lokal untuk mode 'pintar' / berpikir (mis. qwen3:4b-thinking). Kosongkan untuk memakai model di atas")
        pintar = ent(t, c.get("model_pintar", ""))
        lbl(t, "Model lokal untuk melihat layar (harus mendukung gambar, mis. gemma3:4b, qwen2.5vl:3b)")
        visi = ent(t, c.get("model_visi", "gemma3:4b"))
        v_pikir = tk.BooleanVar(value=c.get("tampilkan_pikiran", False))
        v_cari = tk.BooleanVar(value=c.get("cari_otomatis", True))
        lbl(t, "")
        chk(t, "Tampilkan proses berpikir (hanya mode 'pintar')", v_pikir)
        chk(t, "Cari internet otomatis saat perlu", v_cari)

        # --- Cloud
        t = tab("Cloud")
        lbl(t, "Sambungkan ke AI di internet. Butuh API key dari akun developer masing-masing (bukan langganan chat "
               "biasa) dan biaya dihitung per pemakaian. Pesan (dan tangkapan layar jika dipakai) dikirim ke server "
               "mereka. Key disimpan di file config laptop ini, jangan dibagikan.", muted=True)
        keys, models = {}, {}
        for k, nm in (("claude", "Claude (Anthropic)"), ("chatgpt", "ChatGPT (OpenAI)"), ("gemini", "Gemini (Google)")):
            lbl(t, f"{nm}: API key")
            keys[k] = ent(t, c["api_keys"].get(k, ""), show="•")
            lbl(t, f"{nm}: nama model")
            models[k] = ent(t, c["model_cloud"].get(k, ""))

        # --- Keamanan
        t = tab("Keamanan")
        v_pantau = tk.BooleanVar(value=c.get("pantau_keamanan", False))
        lbl(t, "Pemantau latar belakang memeriksa proses, koneksi jaringan, startup, dan deteksi Defender secara "
               "berkala, lalu memberi peringatan HANYA jika ada temuan baru. Ia hanya membaca, tidak mengubah apa pun.",
            muted=True)
        chk(t, "Aktifkan pemantau keamanan otomatis", v_pantau)
        lbl(t, "Periksa setiap berapa menit"); interval = ent(t, str(c.get("interval_pantau_menit", 15)))
        tk.Button(t, text="Periksa laptop sekarang", command=lambda: (w.destroy(), self.aksi_cek()), bg=PANEL, fg=FG,
                  relief="flat", padx=12, pady=6).pack(anchor="w", padx=12, pady=14)

        # --- Skill
        t = tab("Skill")
        lbl(t, "Skill = pengetahuan/aturan tambahan yang selalu diingat AI. Contoh: 'Kalau aku tanya coding, jawab "
               "dengan contoh Python' atau 'Aku kuliah jurusan Informatika semester 3'. Kamu juga bisa mengetik "
               "'ingat: ...' langsung di chat.", muted=True)
        lb = tk.Listbox(t, height=7, bg=PANEL, fg=FG, relief="flat", selectbackground=ACCENT, exportselection=False)
        lb.pack(fill="x", padx=12, pady=4)
        skills = core.load_skills()

        def refresh():
            lb.delete(0, "end")
            for s in skills:
                lb.insert("end", f"{s['nama']}: {s['isi'][:70]}")
        refresh()
        lbl(t, "Nama skill"); s_nama = ent(t, "")
        lbl(t, "Isi / instruksi")
        s_isi = tk.Text(t, height=3, wrap="word", bg=PANEL, fg=FG, relief="flat", insertbackground=FG)
        s_isi.pack(fill="x", padx=12)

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
        row = tk.Frame(t, bg=BG); row.pack(anchor="w", padx=12, pady=8)
        tk.Button(row, text="Tambah", command=tambah, bg=ACCENT, fg="white", relief="flat", padx=14).pack(side="left")
        tk.Button(row, text="Hapus terpilih", command=hapus, bg=PANEL, fg=FG, relief="flat", padx=14).pack(side="left", padx=8)

        def simpan():
            baru = model.get().strip() or c["model"]
            ganti = baru != c["model"]
            try:
                iv = max(1, int(interval.get()))
            except ValueError:
                iv = 15
            c.update(nama_ai=nama_ai.get().strip() or "Nova", nama_pengguna=nama_user.get().strip(),
                     sapaan=sapaan.get().strip() or "Selamat datang kembali", persona=persona.get("1.0", "end").strip(),
                     kata_tidur=csv(k_tidur.get(), c["kata_tidur"]), kata_bangun=csv(k_bangun.get(), c["kata_bangun"]),
                     kata_matikan=csv(k_mati.get(), c["kata_matikan"]), suara=v_suara.get(),
                     mode_respons=mode.get(), model=baru, model_pintar=pintar.get().strip(), model_visi=visi.get().strip() or "gemma3:4b",
                     tampilkan_pikiran=v_pikir.get(), cari_otomatis=v_cari.get(),
                     pantau_keamanan=v_pantau.get(), interval_pantau_menit=iv)
            for k in keys:
                c["api_keys"][k] = keys[k].get().strip()
                c["model_cloud"][k] = models[k].get().strip() or c["model_cloud"][k]
            core.save_config(c)
            self.title_lbl.config(text=c["nama_ai"])
            w.destroy()
            if ganti and not core.model_tersedia(baru):
                self.ready = False
                threading.Thread(target=self.setup_model, daemon=True).start()

        tk.Button(w, text="Simpan", command=simpan, bg=ACCENT, fg="white", relief="flat", padx=24, pady=6).pack(pady=10)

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
        return
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
