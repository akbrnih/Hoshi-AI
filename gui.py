"""Jendela chat AI Lokal (tkinter, tanpa dependensi tambahan)."""
import queue
import sys
import threading
import tkinter as tk
from tkinter import ttk, scrolledtext, messagebox

import core

BG, PANEL, FG, ACCENT, MUTED = "#1e1f26", "#2a2c36", "#e8e8ee", "#6c8cff", "#8a8d9b"
FONT = ("Segoe UI", 11)


class App:
    def __init__(self, root):
        self.root = root
        self.cfg = core.load_config()
        self.history = core.load_memory()
        self.q = queue.Queue()
        self.ready = False
        self.busy = False
        self.is_online = False
        self._tts = None

        root.title("AI Lokal")
        root.geometry("760x640")
        root.minsize(520, 420)
        root.configure(bg=BG)

        # bar atas
        top = tk.Frame(root, bg=PANEL)
        top.pack(fill="x")
        self.title_lbl = tk.Label(top, text=self.cfg["nama_ai"], bg=PANEL, fg=FG, font=("Segoe UI", 14, "bold"))
        self.title_lbl.pack(side="left", padx=12, pady=8)
        self.net_lbl = tk.Label(top, text="● memeriksa...", bg=PANEL, fg=MUTED, font=("Segoe UI", 10))
        self.net_lbl.pack(side="left", padx=6)
        tk.Button(top, text="Pengaturan", command=self.open_settings, bg=BG, fg=FG, relief="flat",
                  padx=10).pack(side="right", padx=8, pady=6)
        tk.Button(top, text="Hapus ingatan", command=self.reset_memory, bg=BG, fg=FG, relief="flat",
                  padx=10).pack(side="right", pady=6)

        # chat
        self.chat = scrolledtext.ScrolledText(root, wrap="word", bg=BG, fg=FG, font=FONT, relief="flat",
                                              padx=14, pady=10, state="disabled", insertbackground=FG)
        self.chat.pack(fill="both", expand=True)
        self.chat.tag_config("ai_name", foreground=ACCENT, font=("Segoe UI", 11, "bold"))
        self.chat.tag_config("user_name", foreground="#7fd48a", font=("Segoe UI", 11, "bold"))
        self.chat.tag_config("think", foreground=MUTED, font=("Segoe UI", 10, "italic"))
        self.chat.tag_config("sys", foreground="#e0b050", font=("Segoe UI", 10))

        # status/progress
        self.status_lbl = tk.Label(root, text="", bg=BG, fg=MUTED, font=("Segoe UI", 10), anchor="w")
        self.status_lbl.pack(fill="x", padx=14)
        self.bar = ttk.Progressbar(root, mode="determinate", maximum=100)

        # input
        bottom = tk.Frame(root, bg=BG)
        bottom.pack(fill="x", padx=10, pady=10)
        self.entry = tk.Entry(bottom, bg=PANEL, fg=FG, font=FONT, relief="flat", insertbackground=FG)
        self.entry.pack(side="left", fill="x", expand=True, ipady=8, padx=(0, 8))
        self.entry.bind("<Return>", self.send)
        self.force_search = tk.BooleanVar(value=False)
        tk.Checkbutton(bottom, text="Cari web", variable=self.force_search, bg=BG, fg=FG, selectcolor=PANEL,
                       activebackground=BG, activeforeground=FG).pack(side="left", padx=4)
        self.send_btn = tk.Button(bottom, text="Kirim", command=self.send, bg=ACCENT, fg="white", relief="flat",
                                  padx=16, pady=6)
        self.send_btn.pack(side="left")

        root.protocol("WM_DELETE_WINDOW", self.on_close)
        root.after(100, self.poll)
        threading.Thread(target=self.setup, daemon=True).start()
        threading.Thread(target=self.net_loop, daemon=True).start()

    # ---------- util UI ----------
    def post(self, *item):
        self.q.put(item)

    def append(self, text, tag=None):
        self.chat.config(state="normal")
        self.chat.insert("end", text, tag)
        self.chat.config(state="disabled")
        self.chat.see("end")

    def poll(self):
        try:
            while True:
                kind, *a = self.q.get_nowait()
                if kind == "progress":
                    teks, frac = a
                    self.status_lbl.config(text=teks)
                    if not self.bar.winfo_ismapped():
                        self.bar.pack(fill="x", padx=14, pady=(0, 4), before=self.entry.master)
                    if frac is None:
                        self.bar.config(mode="indeterminate")
                        self.bar.start(15)
                    else:
                        self.bar.stop()
                        self.bar.config(mode="determinate", value=frac * 100)
                elif kind == "status":
                    self.status_lbl.config(text=a[0])
                elif kind == "net":
                    self.is_online = a[0]
                    self.net_lbl.config(text="● Online" if a[0] else "● Offline (fitur terbatas)",
                                        fg="#7fd48a" if a[0] else "#e0b050")
                elif kind == "ready":
                    self.bar.stop()
                    self.bar.pack_forget()
                    self.status_lbl.config(text="")
                    self.ready = True
                    self.greet()
                elif kind == "hidebar":
                    self.bar.stop()
                    self.bar.pack_forget()
                    self.status_lbl.config(text="Model siap dipakai.")
                elif kind == "fatal":
                    self.bar.stop()
                    self.bar.pack_forget()
                    self.status_lbl.config(text="")
                    self.append(a[0] + "\n", "sys")
                elif kind == "ai_start":
                    self.append(f"\n{self.cfg['nama_ai']}: ", "ai_name")
                elif kind == "token":
                    self.append(a[1], "think" if a[0] == "pikir" else None)
                elif kind == "end":
                    self.append("\n")
                    self.status_lbl.config(text="")
                    self.busy = False
        except queue.Empty:
            pass
        self.root.after(50, self.poll)

    # ---------- setup pertama kali ----------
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
            self.post("ready")
        except Exception as e:
            self.post("fatal", f"Terjadi kesalahan saat persiapan: {e}")

    def net_loop(self):
        import time
        while True:
            self.post("net", core.online())
            time.sleep(10)

    def greet(self):
        nama = self.cfg.get("nama_pengguna")
        sapa = self.cfg["sapaan"] + (f", {nama}!" if nama else "!")
        self.append(f"{self.cfg['nama_ai']}: ", "ai_name")
        self.append(sapa + "\n")
        self.speak(sapa)
        self.entry.focus()

    # ---------- suara ----------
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

    # ---------- chat ----------
    def send(self, event=None):
        teks = self.entry.get().strip()
        if not teks or self.busy or not self.ready:
            return
        self.entry.delete(0, "end")
        self.append("\nKamu: ", "user_name")
        self.append(teks + "\n")
        self.busy = True
        threading.Thread(target=self.reply, args=(teks, self.force_search.get()), daemon=True).start()
        self.force_search.set(False)

    def reply(self, teks, paksa):
        cfg = self.cfg
        konteks = ""
        try:
            mode_online = core.online()
            if mode_online and (paksa or cfg.get("cari_otomatis")):
                self.post("status", "Memikirkan perlu cari atau tidak...")
                query = teks if paksa else core.perlu_cari(teks, cfg)
                if query:
                    self.post("status", f"Mencari di internet: {query}")
                    hasil = core.cari_web(query, cfg.get("jumlah_hasil_cari", 5))
                    if hasil:
                        konteks = f"\n\nHasil pencarian web untuk '{query}':\n{core.format_hasil(hasil)}"
            msgs = [{"role": "system", "content": core.system_prompt(cfg, mode_online)}] + self.history
            msgs.append({"role": "user", "content": teks + konteks})
            self.post("status", "Berpikir...")
            self.post("ai_start")
            penuh = ""
            for jenis, potong in core.stream_chat(msgs, cfg, cfg.get("berpikir", False)):
                if jenis == "pikir" and not cfg.get("tampilkan_pikiran"):
                    continue
                self.post("token", jenis, potong)
                if jenis == "jawab":
                    penuh += potong
            self.history += [{"role": "user", "content": teks}, {"role": "assistant", "content": penuh}]
            core.save_memory(self.history)
            self.speak(penuh)
        except Exception as e:
            self.post("token", "jawab", f"[Gagal menjawab: {e}]")
        self.post("end")

    # ---------- pengaturan ----------
    def reset_memory(self):
        if messagebox.askyesno("Hapus ingatan", "Hapus semua riwayat percakapan?"):
            self.history.clear()
            core.save_memory(self.history)
            self.append("\n(ingatan dihapus)\n", "sys")

    def open_settings(self):
        w = tk.Toplevel(self.root)
        w.title("Pengaturan")
        w.configure(bg=BG)
        w.geometry("520x560")
        w.transient(self.root)

        def lbl(t):
            tk.Label(w, text=t, bg=BG, fg=FG, anchor="w").pack(fill="x", padx=14, pady=(10, 2))

        def ent(val):
            e = tk.Entry(w, bg=PANEL, fg=FG, relief="flat", insertbackground=FG)
            e.insert(0, val)
            e.pack(fill="x", padx=14, ipady=5)
            return e

        lbl("Nama AI")
        nama_ai = ent(self.cfg["nama_ai"])
        lbl("Namamu")
        nama_user = ent(self.cfg.get("nama_pengguna", ""))
        lbl("Kalimat sapaan saat menyala")
        sapaan = ent(self.cfg["sapaan"])
        lbl("Model (ollama), contoh: qwen3:4b, qwen3:8b, llama3.2:3b")
        model = ttk.Combobox(w, values=core.daftar_model())
        model.set(self.cfg["model"])
        model.pack(fill="x", padx=14)
        lbl("Kepribadian AI")
        persona = tk.Text(w, height=7, wrap="word", bg=PANEL, fg=FG, relief="flat", insertbackground=FG)
        persona.insert("1.0", self.cfg["persona"])
        persona.pack(fill="x", padx=14)

        v = {k: tk.BooleanVar(value=self.cfg.get(k, False))
             for k in ("berpikir", "tampilkan_pikiran", "cari_otomatis", "suara")}
        for k, t in (("berpikir", "Mode berpikir (lebih pintar, agak lambat)"),
                     ("tampilkan_pikiran", "Tampilkan proses berpikir"),
                     ("cari_otomatis", "Cari internet otomatis saat perlu"),
                     ("suara", "Suara AI (membaca jawaban)")):
            tk.Checkbutton(w, text=t, variable=v[k], bg=BG, fg=FG, selectcolor=PANEL, activebackground=BG,
                           activeforeground=FG, anchor="w").pack(fill="x", padx=14, pady=1)

        def simpan():
            baru = model.get().strip() or self.cfg["model"]
            ganti_model = baru != self.cfg["model"]
            self.cfg.update(nama_ai=nama_ai.get().strip() or "Nova", nama_pengguna=nama_user.get().strip(),
                            sapaan=sapaan.get().strip() or "Selamat datang kembali",
                            persona=persona.get("1.0", "end").strip(), model=baru,
                            **{k: x.get() for k, x in v.items()})
            core.save_config(self.cfg)
            self.title_lbl.config(text=self.cfg["nama_ai"])
            w.destroy()
            if ganti_model and not core.model_tersedia(baru):
                self.ready = False
                threading.Thread(target=self.setup_model, daemon=True).start()

        tk.Button(w, text="Simpan", command=simpan, bg=ACCENT, fg="white", relief="flat", padx=20,
                  pady=6).pack(pady=14)

    def setup_model(self):
        try:
            if not core.online():
                self.post("fatal", "Model baru perlu diunduh, tapi kamu sedang offline.")
                self.ready = True
                return
            core.pull_model(self.cfg["model"], lambda t, f: self.post("progress", t, f))
            self.ready = True
            self.post("hidebar")
        except Exception as e:
            self.post("fatal", f"Gagal mengunduh model: {e}")

    def on_close(self):
        core.save_config(self.cfg)
        self.root.destroy()


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
