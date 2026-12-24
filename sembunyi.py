"""Mode sembunyi: hanya ikon kecil; jendela tidak ikut rekaman/screenshot, taskbar, atau Alt+Tab."""
import sys
import tkinter as tk

from PIL import Image, ImageTk

import ui_theme as T

KEY, UKURAN = "#010203", 56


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
        if sys.platform == "win32":
            w.attributes("-transparentcolor", KEY)
        im = Image.open(T.asset("icon_ico")).convert("RGBA").resize((UKURAN, UKURAN), Image.Resampling.LANCZOS)
        bg = Image.new("RGB", im.size, (1, 2, 3))
        bg.paste(im, (0, 0), im.getchannel("A").point(lambda v: 255 if v > 100 else 0))
        self.img = ImageTk.PhotoImage(bg)
        lb = tk.Label(w, image=self.img, bg=KEY, bd=0, cursor="hand2")
        lb.pack()
        lb.bind("<Button-1>", lambda e: app.set_sembunyi(False))
        lb.bind("<Button-3>", self.menu)

    def show(self):
        L, T_, R, B = self.app.mascot.work_area()
        self.pos = (L + 12, B - UKURAN - 12)
        self.win.geometry(f"{UKURAN}x{UKURAN}+{self.pos[0]}+{self.pos[1]}")
        self.win.deiconify()
        lindungi(self.win)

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
