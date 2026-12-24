"""Pop up awan di samping maskot: tanya AI, jawaban tampil sepotong-sepotong tiap 3 detik."""
import re
import sys
import tkinter as tk

import sembunyi
from ui_theme import FONT

KEY, FILL, LINE, TEXT = "#010203", "#eaf2ff", "#6fa8ff", "#10213f"
W, H, BATAS, JEDA = 340, 260, 140, 3000


class Awan:
    def __init__(self, mascot):
        self.m, self.app = mascot, mascot.app
        self.buf, self.done, self.job, self.paging = "", True, None, False
        w = self.win = tk.Toplevel(mascot.root)
        w.withdraw()
        w.overrideredirect(True)
        w.attributes("-topmost", True)
        w.attributes("-alpha", 0.9)  # agak transparan
        if sys.platform == "win32":
            w.attributes("-transparentcolor", KEY)
        cv = tk.Canvas(w, width=W, height=H, bg=KEY, highlightthickness=0)
        cv.pack()
        puff = [(65, 65, 45), (135, 48, 45), (210, 48, 45), (275, 68, 45), (290, 130, 45), (272, 180, 45),
                (205, 192, 45), (130, 192, 45), (65, 178, 45), (48, 122, 45), (60, 238, 12), (35, 251, 7)]
        for extra, color in ((3, LINE), (0, FILL)):
            for x, y, r in puff:
                cv.create_oval(x - r - extra, y - r - extra, x + r + extra, y + r + extra, fill=color, outline="")
            cv.create_rectangle(55 - extra, 55 - extra, 285 + extra, 190 + extra, fill=color, outline="")
        self.label = tk.Label(w, bg=FILL, fg=TEXT, font=(FONT, 10), wraplength=255, justify="left", anchor="nw")
        self.label.place(x=42, y=42, width=260, height=128)
        self.entry = tk.Entry(w, bg="white", fg=TEXT, insertbackground=TEXT, relief="flat", font=(FONT, 10))
        self.entry.place(x=45, y=180, width=215, height=28)
        self.entry.bind("<Return>", self.ask)
        for text, x, cmd in (("➤", 266, self.ask), ("✕", 288, self.hide)):
            y = 180 if text == "➤" else 22
            tk.Button(w, text=text, command=cmd, bg=FILL, fg=TEXT, relief="flat", bd=0).place(x=x, y=y, width=30, height=28)
        w.bind("<Escape>", lambda e: self.hide())

    def toggle(self):
        self.hide() if self.win.state() != "withdrawn" else self.show()

    def show(self, focus=True):
        if not self.label.cget("text"):
            self.label.config(text="Mau tanya apa? ✨")
        self.win.deiconify()
        self.follow()
        self.win.lift()
        hidden = self.app.cfg.get("mode_sembunyi")
        self.win.attributes("-alpha", 0.6 if hidden else 0.9)
        sembunyi.lindungi(self.win, bool(hidden and self.app.cfg.get("anti_rekam")))
        if focus:
            self.entry.focus_force()

    def hide(self):
        self.win.withdraw()

    def follow(self):
        ikon = self.app.ikon
        if self.app.cfg.get("mode_sembunyi") and ikon:
            (x, y), mw = ikon.pos, sembunyi.UKURAN
        elif self.m.pos and self.m.size:
            (x, y), mw = self.m.pos, self.m.size[0]
        else:
            return
        L, T, R, B = self.m._bounds()
        ax = x + mw - 30
        if ax + W > R:
            ax = x - W + 30
        self.win.geometry(f"+{int(max(L, ax))}+{int(max(T, min(y - 40, B - H)))}")

    def ask(self, event=None):
        teks = self.entry.get().strip()
        if teks and self.app.ask_from_cloud(teks):
            self.entry.delete(0, "end")

    def begin(self):
        self.cancel()
        self.buf, self.done, self.paging = "", False, False
        self.label.config(text="Berpikir... 💭")
        self.job = self.win.after(300, self.page)

    def feed(self, text):
        self.buf += text

    def finish(self):
        self.done = True

    def say(self, text):
        self.begin()
        self.feed(text)
        self.finish()

    def page(self):
        """Ambil potongan berikutnya (utamakan akhir kalimat); ganti tiap 3 detik."""
        t = re.sub(r"\s+", " ", re.sub(r"[*#`]+", "", self.buf)).lstrip()
        if len(t) > BATAS:
            ends = [m.end() for m in re.finditer(r"[.!?…]\s", t[:BATAS])]
            cut = ends[-1] if ends and ends[-1] > 40 else (t.rfind(" ", 0, BATAS) + 1 or BATAS)
        else:
            cut = len(t) if self.done else 0
        if cut:
            self.buf = t[cut:]
            self.label.config(text=t[:cut].strip())
            self.paging = True
            self.app.mascot_state(None)
            self.job = self.win.after(JEDA, self.page)
        elif self.done:
            self.job, self.paging = None, False
            self.app.from_cloud = False
            self.app.mascot_state(None)
        else:
            self.job = self.win.after(300, self.page)

    def cancel(self):
        if self.job:
            self.win.after_cancel(self.job)
            self.job = None

    def stop(self):
        self.cancel()
        if not self.done or self.paging:
            self.label.config(text="(dihentikan)")
        self.buf, self.done, self.paging = "", True, False
