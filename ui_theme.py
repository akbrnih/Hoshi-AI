"""Tema & komponen UI Hoshicorn (Capricorn Celestial Midnight) untuk tkinter."""
import json
import sys
import tkinter as tk
from tkinter import ttk
from tkinter import font as tkfont

import core

try:
    from PIL import Image, ImageTk
    HAS_PIL = True
except Exception:  # pragma: no cover
    HAS_PIL = False

THEME = json.loads((core.resource_dir() / "theme.json").read_text(encoding="utf-8"))
C = THEME["colors"]
FONT = THEME["fonts"]["family"]


def asset(key):
    return str(core.resource_dir() / THEME["assets"][key])


def mix(c1, c2, t):
    """Campur dua warna hex: t=0 -> c1, t=1 -> c2."""
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


AI_FILL = mix(C["bg_surface"], C["accent_primary"], 0.14)
AI_BORDER = mix(C["bg_surface"], C["accent_primary"], 0.55)
USER_FILL = mix(C["bg_surface"], C["status_online"], 0.12)
USER_BORDER = mix(C["bg_surface"], C["status_online"], 0.55)


def round_rect(cv, x1, y1, x2, y2, r, **kw):
    pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2, x2 - r, y2,
           x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
    return cv.create_polygon(pts, smooth=True, **kw)


def dark_titlebar(win):
    """Title bar gelap di Windows 10/11 (sesuai mockup). Dicoba lagi setelah jendela tampil."""
    if sys.platform != "win32":
        return

    def apply():
        try:
            import ctypes
            u = ctypes.windll.user32
            u.GetAncestor.argtypes, u.GetAncestor.restype = [ctypes.c_void_p, ctypes.c_uint], ctypes.c_void_p
            win.update_idletasks()
            child = win.winfo_id()
            hwnd = u.GetAncestor(child, 2) or child  # jendela induk (GA_ROOT)
            v = ctypes.c_int(1)
            for attr in (20, 19):  # DWMWA_USE_IMMERSIVE_DARK_MODE (Win10 1903+/Win11, lalu versi lama)
                ctypes.windll.dwmapi.DwmSetWindowAttribute(ctypes.c_void_p(hwnd), attr, ctypes.byref(v), 4)
            u.SetWindowPos(ctypes.c_void_p(hwnd), None, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0004 | 0x0010 | 0x0020)  # paksa gambar ulang
        except Exception:
            pass
    for ms in (60, 500):
        try:
            win.after(ms, apply)
        except Exception:
            pass


def set_icon(win):
    try:
        win.iconbitmap(asset("icon_ico"))
    except Exception:
        pass


def setup_styles(root):
    s = ttk.Style(root)
    try:
        s.theme_use("clam")
    except tk.TclError:
        pass
    s.configure("Hoshicorn.TNotebook", background=C["bg_main"], borderwidth=0, bordercolor=C["border"],
                lightcolor=C["bg_main"], darkcolor=C["bg_main"], tabmargins=(0, 0, 0, 0))
    s.configure("Hoshicorn.TNotebook.Tab", background=C["bg_surface"], foreground=C["text_secondary"],
                padding=(14, 7), font=(FONT, 9, "bold"), borderwidth=0, bordercolor=C["bg_main"],
                lightcolor=C["bg_surface"], darkcolor=C["bg_surface"])
    s.map("Hoshicorn.TNotebook.Tab",
          background=[("selected", C["accent_primary"]), ("active", C["bg_hover"])],
          foreground=[("selected", "#07101f"), ("active", C["text_primary"])],
          lightcolor=[("selected", C["accent_primary"])], darkcolor=[("selected", C["accent_primary"])],
          bordercolor=[("selected", C["accent_primary"])])
    s.configure("Hoshicorn.TCombobox", fieldbackground=C["bg_input"], background=C["bg_surface"],
                foreground=C["text_primary"], arrowcolor=C["accent_ice"], bordercolor=C["border"],
                lightcolor=C["border"], darkcolor=C["border"], padding=4)
    s.map("Hoshicorn.TCombobox", fieldbackground=[("readonly", C["bg_input"]), ("disabled", C["bg_input"])],
          foreground=[("readonly", C["text_primary"])],
          selectbackground=[("readonly", C["bg_input"])], selectforeground=[("readonly", C["text_primary"])],
          background=[("active", C["bg_hover"])])
    root.option_add("*TCombobox*Listbox.background", C["bg_surface"])
    root.option_add("*TCombobox*Listbox.foreground", C["text_primary"])
    root.option_add("*TCombobox*Listbox.selectBackground", C["accent_primary"])
    root.option_add("*TCombobox*Listbox.selectForeground", "#07101f")
    root.option_add("*TCombobox*Listbox.font", (FONT, 10))
    s.layout("Hoshicorn.Vertical.TScrollbar",
             [("Vertical.Scrollbar.trough", {"sticky": "ns", "children": [
                 ("Vertical.Scrollbar.thumb", {"expand": "1", "sticky": "nswe"})]})])
    s.configure("Hoshicorn.Vertical.TScrollbar", troughcolor=C["bg_surface"], background=C["border"],
                bordercolor=C["bg_surface"], lightcolor=C["border"], darkcolor=C["border"], width=9, gripcount=0)
    s.map("Hoshicorn.Vertical.TScrollbar", background=[("active", C["accent_primary"]), ("pressed", C["accent_primary"])])
    s.configure("Hoshicorn.Horizontal.TProgressbar", troughcolor=C["bg_input"], background=C["accent_primary"],
                bordercolor=C["bg_surface"], lightcolor=C["accent_primary"], darkcolor=C["accent_primary"], thickness=5)


# ---------- tombol bulat ----------
KINDS = {
    "normal": (C["bg_surface"], C["bg_hover"], C["text_primary"], C["border"]),
    "primary": (C["accent_primary"], C["accent_hover"], "#07101f", C["accent_primary"]),
    "danger": (C["accent_danger"], C["accent_danger_hover"], "#ffffff", C["accent_danger"]),
}


class RButton(tk.Canvas):
    def __init__(self, parent, text, command=None, kind="normal", padx=14, pady=7, radius=10, min_width=0):
        super().__init__(parent, bg=parent.cget("bg"), highlightthickness=0, bd=0, cursor="hand2")
        self.command, self.kind, self.text = command, kind, text
        self.padx, self.pady, self.radius, self.min_width = padx, pady, radius, min_width
        self.hover = False
        self.fnt = tkfont.Font(family=FONT, size=9, weight="bold" if kind != "normal" else "normal")
        self.bind("<Enter>", lambda e: self._hover(True))
        self.bind("<Leave>", lambda e: self._hover(False))
        self.bind("<ButtonRelease-1>", self._click)
        self._draw()

    def _hover(self, v):
        self.hover = v
        self._draw()

    def _click(self, e):
        if 0 <= e.x <= self.winfo_width() and 0 <= e.y <= self.winfo_height() and self.command:
            self.command()

    def set(self, text=None, kind=None):
        if text is not None:
            self.text = text
        if kind is not None:
            self.kind = kind
            self.fnt.configure(weight="bold" if kind != "normal" else "normal")
        self._draw()

    def _draw(self):
        fill, hov, fg, border = KINDS[self.kind]
        w = max(self.min_width, self.fnt.measure(self.text) + 2 * self.padx)
        h = self.fnt.metrics("linespace") + 2 * self.pady
        self.config(width=w, height=h)
        self.delete("all")
        round_rect(self, 1, 1, w - 1, h - 1, self.radius, fill=hov if self.hover else fill, outline=border)
        self.create_text(w / 2, h / 2, text=self.text, fill=fg, font=self.fnt)


class Badge(tk.Canvas):
    """Lencana status bulat: ● Online / Offline / Tidur."""
    def __init__(self, parent):
        super().__init__(parent, bg=parent.cget("bg"), highlightthickness=0, bd=0)
        self.fnt = tkfont.Font(family=FONT, size=9, weight="bold")
        self.set("memeriksa...", C["text_secondary"])

    def set(self, text, color):
        w = self.fnt.measure(text) + 36
        h = 24
        self.config(width=w, height=h)
        self.delete("all")
        round_rect(self, 1, 1, w - 1, h - 1, 11, fill=mix(C["bg_header"], color, 0.14), outline=mix(C["bg_header"], color, 0.6))
        self.create_oval(10, 8, 18, 16, fill=color, outline=color)
        self.create_text(24, h / 2, text=text, fill=color, font=self.fnt, anchor="w")


class RoundEntry(tk.Canvas):
    """Kotak input bulat dengan placeholder."""
    def __init__(self, parent, placeholder="", height=44):
        super().__init__(parent, bg=parent.cget("bg"), highlightthickness=0, bd=0, height=height)
        self.h, self.placeholder, self.ph_on = height, placeholder, False
        self.focused = False
        self.entry = tk.Entry(self, bg=C["bg_input"], fg=C["text_primary"], insertbackground=C["accent_ice"],
                              relief="flat", bd=0, highlightthickness=0, font=(FONT, 10))
        self.win = self.create_window(14, height / 2, anchor="w", window=self.entry)
        self.bind("<Configure>", self._resize)
        self.entry.bind("<FocusIn>", lambda e: self._focus(True))
        self.entry.bind("<FocusOut>", lambda e: self._focus(False))
        self._show_ph()

    def _resize(self, e=None):
        w = self.winfo_width()
        tk.Canvas.delete(self, "bg")
        round_rect(self, 1, 1, w - 1, self.h - 1, 12, fill=C["bg_input"],
                   outline=C["accent_primary"] if self.focused else C["border"], tags="bg")
        self.tag_lower("bg")
        self.itemconfigure(self.win, width=max(20, w - 28))

    def _focus(self, v):
        self.focused = v
        if v and self.ph_on:
            self.entry.delete(0, "end")
            self.entry.config(fg=C["text_primary"])
            self.ph_on = False
        elif not v and not self.entry.get():
            self._show_ph()
        self._resize()

    def _show_ph(self):
        if not self.entry.get():
            self.entry.insert(0, self.placeholder)
            self.entry.config(fg=C["text_secondary"])
            self.ph_on = True

    def set_placeholder(self, t):
        was = self.ph_on
        self.placeholder = t
        if was:
            self.entry.delete(0, "end")
            self.ph_on = False
            self._show_ph()

    def get(self):
        return "" if self.ph_on else self.entry.get()

    def delete(self, a, b):
        if not self.ph_on:
            self.entry.delete(a, b)

    def focus(self):
        self.entry.focus_set()

    def bind(self, seq=None, func=None, add=None):
        if seq == "<Return>":
            return self.entry.bind(seq, func, add)
        return super().bind(seq, func, add)


# ---------- balon chat ----------
class Bubble(tk.Canvas):
    PADX, PADY = 14, 10

    def __init__(self, parent, role, name, wheel, maxw=520):
        super().__init__(parent, bg=C["bg_surface"], highlightthickness=0, bd=0, cursor="arrow")
        self.role, self.name, self.maxw = role, name, maxw
        self.fill = USER_FILL if role == "user" else AI_FILL
        self.border = USER_BORDER if role == "user" else AI_BORDER
        self.fmain = tkfont.Font(family=FONT, size=10)
        self.fname = tkfont.Font(family=FONT, size=9, weight="bold")
        self.name_id = self.create_text(self.PADX, self.PADY, anchor="nw", text=name, font=self.fname,
                                        fill=C["text_user_name"] if role == "user" else C["text_ai_name"])
        self.txt = tk.Text(self, bg=self.fill, fg=C["text_primary"], relief="flat", bd=0, highlightthickness=0,
                           wrap="word", font=self.fmain, padx=0, pady=0, height=1, width=10, cursor="xterm",
                           selectbackground=C["bg_hover"], takefocus=0, state="disabled")
        self.txt.tag_configure("think", foreground=C["text_secondary"], font=(FONT, 9, "italic"))
        self.win = self.create_window(self.PADX, 30, anchor="nw", window=self.txt)
        self.txt.bind("<Button-1>", lambda e: self.txt.focus_set())
        self.txt.bind("<Control-a>", lambda e: (self.txt.tag_add("sel", "1.0", "end-1c"), "break")[1])
        for w in (self, self.txt):
            w.bind("<MouseWheel>", wheel)
            w.bind("<Button-4>", wheel)
            w.bind("<Button-5>", wheel)

    def append(self, text, kind="jawab"):
        self.txt.config(state="normal")
        self.txt.insert("end", text, "think" if kind == "pikir" else "")
        self.txt.config(state="disabled")

    def get_text(self):
        return self.txt.get("1.0", "end-1c")

    def relayout(self, maxw=None):
        if maxw:
            self.maxw = maxw
        px, py = self.PADX, self.PADY
        wrap = max(140, self.maxw - 2 * px)
        text = self.get_text()
        need = max([self.fmain.measure(l) for l in text.split("\n")] or [0]) + 10
        w = int(max(min(need, wrap), self.fname.measure(self.name), 48))
        # beri tinggi sangat besar dulu supaya semua baris tergambar, lalu ukur bawah baris terakhir
        self.itemconfigure(self.win, width=w, height=6000)
        self.update_idletasks()
        h = 0
        try:
            info = self.txt.dlineinfo("end-1c")
            if info:
                h = info[1] + info[3]
        except tk.TclError:
            pass
        if not h:
            try:
                r = self.txt.count("1.0", "end", "ypixels")
                h = (r[0] if isinstance(r, (tuple, list)) else r) or 0
            except tk.TclError:
                pass
        ls = self.fmain.metrics("linespace")
        if h < ls:
            n = sum(max(1, -(-self.fmain.measure(p) // w)) for p in text.split("\n"))
            h = n * ls
        self.itemconfigure(self.win, height=h)
        ny = py + self.fname.metrics("linespace") + 4
        self.coords(self.win, px, ny)
        tw, th = w + 2 * px, ny + h + py
        self.config(width=tw, height=th)
        self.delete("bg")
        round_rect(self, 1, 1, tw - 1, th - 1, 12, fill=self.fill, outline=self.border, tags="bg")
        self.tag_lower("bg")


class Header(tk.Canvas):
    """Header: latar bintang + logo, judul, lencana status, pilihan otak, dan tombol. Semuanya digambar di
    satu kanvas sehingga latar tampak menyatu (tanpa kotak di belakang tiap elemen)."""
    H = 62

    def __init__(self, parent, title, logo=None, bg_src=None):
        super().__init__(parent, height=self.H, bg=C["bg_header"], highlightbackground=C["border"],
                         highlightthickness=1, bd=0)
        self.title, self.logo, self.bg_src = title, logo, bg_src
        self.badge = ("memeriksa...", C["text_secondary"])
        self.buttons, self.combo, self._pos, self._bgw, self._bgphoto = [], None, {}, 0, None
        self.ft = tkfont.Font(family=FONT, size=14, weight="bold")
        self.fb = tkfont.Font(family=FONT, size=9, weight="bold")
        self.fbtn = tkfont.Font(family=FONT, size=9)
        self.bind("<Configure>", lambda e: self.render())

    def set_title(self, t):
        self.title = t
        self.render()

    def set_badge(self, text, color):
        self.badge = (text, color)
        self.render()

    def add_button(self, key, text, cmd):
        self.buttons.append((key, text, cmd))

    def attach_combo(self, widget):
        self.combo = widget

    def button_pos(self, key):
        x1, y1, x2, y2 = self._pos.get(key, (0, 0, 0, self.H))
        return self.winfo_rootx() + int(x1) + 1, self.winfo_rooty() + int(y2) + 3

    def _hover(self, poly, on):
        self.itemconfigure(poly, fill=C["bg_hover"] if on else mix(C["bg_header"], C["bg_surface"], 0.75))
        self.config(cursor="hand2" if on else "")

    def render(self):
        w = self.winfo_width() - 2
        if w < 50:
            return
        self.delete("all")
        cy = self.H / 2
        if self.bg_src is not None:
            if w != self._bgw:
                self._bgw = w
                self._bgphoto = ImageTk.PhotoImage(self.bg_src.resize((w, self.H), Image.Resampling.BILINEAR))
            self.create_image(0, 0, anchor="nw", image=self._bgphoto)
        x = 14
        if self.logo is not None:
            self.create_image(x, cy, anchor="w", image=self.logo)
            x += self.logo.width() + 10
        self.create_text(x, cy, anchor="w", text=self.title, fill=C["text_primary"], font=self.ft)
        x += self.ft.measure(self.title) + 14
        text, color = self.badge
        bw, bh = self.fb.measure(text) + 36, 24
        round_rect(self, x, cy - bh / 2, x + bw, cy + bh / 2, 11, fill=mix(C["bg_header"], color, 0.14),
                   outline=mix(C["bg_header"], color, 0.6))
        self.create_oval(x + 10, cy - 4, x + 18, cy + 4, fill=color, outline=color)
        self.create_text(x + 24, cy, text=text, fill=color, font=self.fb, anchor="w")
        x += bw + 12
        if self.combo is not None:
            self.create_window(x, cy, anchor="w", window=self.combo)
        rx = w - 14
        self._pos = {}
        for key, text, cmd in reversed(self.buttons):
            bw, bh = self.fbtn.measure(text) + 30, 32
            x1, y1 = rx - bw, cy - bh / 2
            poly = round_rect(self, x1, y1, rx, y1 + bh, 10, fill=mix(C["bg_header"], C["bg_surface"], 0.75),
                              outline=C["border"])
            txt = self.create_text((x1 + rx) / 2, cy, text=text, fill=C["text_primary"], font=self.fbtn)
            for item in (poly, txt):
                self.tag_bind(item, "<Enter>", lambda e, p=poly: self._hover(p, True))
                self.tag_bind(item, "<Leave>", lambda e, p=poly: self._hover(p, False))
                self.tag_bind(item, "<ButtonRelease-1>", lambda e, c=cmd: c())
            self._pos[key] = (x1, y1, rx, y1 + bh)
            rx = x1 - 8
