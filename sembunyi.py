"""Mode sembunyi: hanya ikon kecil; jendela tidak ikut rekaman/screenshot, taskbar, atau Alt+Tab."""
import sys
import tkinter as tk

from PIL import Image, ImageTk

import ui_theme as T

UKURAN = 56


def lindungi(win, on=True):
    """Windows 10 2004+: kecualikan jendela dari tangkapan layar aplikasi lain."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        u = ctypes.windll.user32
        u.GetAncestor.argtypes, u.GetAncestor.restype = [ctypes.c_void_p, ctypes.c_uint], ctypes.c_void_p
        u.SetWindowDisplayAffinity.argtypes = [ctypes.c_void_p, ctypes.c_uint]
        win.update_idletasks()
        u.SetWindowDisplayAffinity(u.GetAncestor(win.winfo_id(), 2), 0x11 if on else 0)
    except Exception:
        pass


class Ikon:
    def __init__(self, app):
        self.app = app
        w = self.win = tk.Toplevel(app.root)
        w.withdraw()
        w.overrideredirect(True)
        w.attributes("-topmost", True)
        w.attributes("-alpha", 0.75)
        im = Image.open(T.asset("icon_ico")).convert("RGBA").resize((UKURAN, UKURAN), Image.Resampling.LANCZOS)
        bg = Image.new("RGB", im.size, (26, 42, 74))
        bg.paste(im, (0, 0), im.getchannel("A"))
        self.img = ImageTk.PhotoImage(bg)
        lb = tk.Label(w, image=self.img, bg="#6fa8ff", bd=2, cursor="hand2")
        lb.pack()
        lb.bind("<Button-1>", lambda e: app.set_sembunyi(False))
        lb.bind("<Button-3>", self.menu)

    def show(self):
        m = self.app.mascot
        L, atas, R, B = m.work_area()
        x, y = L + 12, B - UKURAN - 16
        if m.pos and m.size:  # tempat maskot tadi berdiri, pasti ada di layar
            x, y = m.pos[0] + m.size[0] // 2 - UKURAN // 2, m.pos[1] + m.size[1] - UKURAN - 8
        self.pos = (int(min(max(x, L), R - UKURAN - 4)), int(min(max(y, atas), B - UKURAN - 4)))
        self.win.geometry(f"{UKURAN + 4}x{UKURAN + 4}+{self.pos[0]}+{self.pos[1]}")
        self.win.deiconify()
        self.win.attributes("-topmost", True)
        self.win.lift()

    def hide(self):
        self.win.withdraw()

    def menu(self, e):
        m = tk.Menu(self.win, tearoff=0)
        cloud = self.app.mascot.cloud
        if self.app.busy or cloud.paging:
            m.add_command(label="■ Berhenti", command=self.app.stop_all)
        m.add_command(label="Pop up awan (transparan)", command=cloud.show)
        m.add_command(label="Chat (transparan)", command=self.app.show_chat)
        m.add_command(label="Kembali normal", command=lambda: self.app.set_sembunyi(False))
        m.add_separator()
        m.add_command(label="Tutup aplikasi", command=self.app.quit_now)
        try:
            self.win.focus_force()
            m.tk_popup(e.x_root, e.y_root)
        finally:
            m.grab_release()
