"""Maskot desktop Hoshicorn: karakter animasi transparan yang bisa digeser dan punya menu klik kanan.

Animasi dibaca dari file .zip (atau folder) berisi frame PNG bernama  <nama>_<nomor>.png  (contoh: berpikir_000.png)
dan metadata.json opsional (fps, loop). Nama di depan garis bawah menjadi nama animasi:
  idle / berpikir / bicara / tidur dipakai otomatis; nama lain bisa dipilih manual dari menu klik kanan.
Taruh animasi baru di  %APPDATA%\\AILokal\\animasi\\  (tidak perlu dibongkar dan tidak perlu build ulang).
"""
import io
import json
import queue
import re
import sys
import threading
import time
import zipfile
from collections import OrderedDict
from pathlib import Path
import tkinter as tk

from PIL import Image, ImageChops, ImageTk

import awan
import core

FRAME_RE = re.compile(r"^([A-Za-z]+)_(\d+)\.(?:png|webp)$")
KEY_RGB = (1, 2, 3)
KEY = "#010203"
SIZES = [("Kecil", 300), ("Sedang", 400), ("Besar", 520)]
# (keadaan tubuh, yang diminta) -> (animasi, sekali putar?, keadaan tubuh sesudahnya)
def next_clip(posture, want):
    if posture == "stand":
        return {"berpikir": ("mikirmulai", True, "think"), "bicara": ("bicara", False, "talk"),
                "tidur": ("duduk", True, "sit")}.get(want, ("diam", False, "stand"))
    if posture == "think":
        return {"berpikir": ("berpikir", False, "think"),
                "bicara": ("mikirbicara", True, "talk")}.get(want, ("tidaktau", True, "stand"))
    if posture == "talk":
        return ("bicara", False, "talk") if want == "bicara" else ("bicarasudah", True, "stand")
    if want == "tidur":  # sit -> mengantuk sekali, lalu asleep -> ulang bagian tertidur
        return ("tidur", posture == "sit", "asleep")
    return ("bangun", True, "stand")


# ---------- membaca animasi ----------
class Anim:
    def __init__(self, state, path, members, fps, is_zip):
        self.state, self.path, self.members, self.fps, self.is_zip = state, path, members, fps, is_zip

    def frames_bytes(self):
        if self.is_zip:
            with zipfile.ZipFile(self.path) as z:
                for n in self.members:
                    yield z.read(n)
        else:
            for n in self.members:
                yield (Path(self.path) / n).read_bytes()


def _group(names):
    g = {}
    for n in names:
        m = FRAME_RE.match(n.replace("\\", "/").split("/")[-1])
        if m:
            g.setdefault(m.group(1).lower(), []).append((int(m.group(2)), n))
    return {s: [n for _, n in sorted(v)] for s, v in g.items()}


def _fps(meta):
    try:
        return max(1.0, min(60.0, float(meta.get("fps", 30))))
    except (TypeError, ValueError):
        return 30.0


def read_source(p):
    p = Path(p)
    out = []
    if p.suffix.lower() == ".zip":
        with zipfile.ZipFile(p) as z:
            names = z.namelist()
            meta = {}
            for n in names:
                if n.replace("\\", "/").split("/")[-1].lower() == "metadata.json":
                    try:
                        meta = json.loads(z.read(n).decode("utf-8"))
                    except Exception:
                        pass
        for s, mem in _group(names).items():
            out.append(Anim(s, p, mem, _fps(meta), True))
    elif p.is_dir():
        names = [str(f.relative_to(p)) for f in p.rglob("*.png")]
        meta = {}
        for f in p.rglob("metadata.json"):
            try:
                meta = json.loads(f.read_text(encoding="utf-8"))
            except Exception:
                pass
            break
        for s, mem in _group(names).items():
            out.append(Anim(s, p, mem, _fps(meta), False))
    return out


def scan():
    """Kumpulkan semua animasi. Folder pengguna menimpa bawaan untuk nama yang sama."""
    anims = {}
    for base in (core.resource_dir() / "assets" / "animasi", core.data_dir() / "animasi"):
        if not base.is_dir():
            continue
        for p in sorted(base.iterdir()):
            try:
                for a in read_source(p):
                    anims[a.state] = a
            except Exception:
                continue
    return anims


def load_frames(anim, target_h):
    """Muat semua frame, potong sesuai area karakter, lalu skala ke tinggi target (di thread latar)."""
    imgs = [Image.open(io.BytesIO(b)).convert("RGBA") for b in anim.frames_bytes()]
    ub = None
    for im in imgs:
        b = im.getchannel("A").getbbox()
        if b:
            ub = b if ub is None else (min(ub[0], b[0]), min(ub[1], b[1]), max(ub[2], b[2]), max(ub[3], b[3]))
    if ub is None:
        raise ValueError("frame kosong")
    m = 4
    if imgs[0].size == (297, 526):  # animasi bawaan: kanvas seragam, jangan dipotong
        ub, m = (0, 0, 297, 526), 0
    box = (max(0, ub[0] - m), max(0, ub[1] - m), min(imgs[0].width, ub[2] + m), min(imgs[0].height, ub[3] + m))
    scale = target_h / (box[3] - box[1])
    w = max(1, round((box[2] - box[0]) * scale))
    return [im.crop(box).resize((w, target_h), Image.Resampling.LANCZOS) for im in imgs]


def load_static(target_h):
    im = Image.open(core.resource_dir() / "assets" / "hoshicorn_chibi.png").convert("RGBA")
    w = round(im.width * target_h / im.height)
    return [im.resize((w, target_h), Image.Resampling.LANCZOS)]


def work_area(root):
    if sys.platform == "win32":
        try:
            import ctypes
            from ctypes import wintypes
            r = wintypes.RECT()
            ctypes.windll.user32.SystemParametersInfoW(0x30, 0, ctypes.byref(r), 0)  # SPI_GETWORKAREA
            return r.left, r.top, r.right, r.bottom
        except Exception:
            pass
    return 0, 0, root.winfo_screenwidth(), root.winfo_screenheight() - 40


# ---------- penggambar ----------
class Prepared:
    def __init__(self, items, w, h, fps, renderer):
        self.items, self.w, self.h, self.fps, self.renderer = items, w, h, fps, renderer

    @property
    def n(self):
        return len(self.items)

    def free(self):
        self.renderer.free(self)


def premultiplied_bgra(im):
    r, g, b, a = im.split()
    r, g, b = (ImageChops.multiply(c, a) for c in (r, g, b))
    return Image.merge("RGBA", (b, g, r, a)).tobytes()  # urutan byte B,G,R,A


class LayeredRenderer:
    """Jendela transparan per-piksel (Windows, UpdateLayeredWindow): tepi halus tanpa pinggiran."""
    name = "halus"

    def __init__(self, win):
        import ctypes
        from ctypes import wintypes
        self.ct, self.wt, self.win = ctypes, wintypes, win
        c_void_p = ctypes.c_void_p

        class BLEND(ctypes.Structure):
            _fields_ = [("op", ctypes.c_ubyte), ("flags", ctypes.c_ubyte), ("alpha", ctypes.c_ubyte), ("fmt", ctypes.c_ubyte)]

        class BIH(ctypes.Structure):
            _fields_ = [("size", wintypes.DWORD), ("w", wintypes.LONG), ("h", wintypes.LONG), ("planes", wintypes.WORD),
                        ("bpp", wintypes.WORD), ("comp", wintypes.DWORD), ("img", wintypes.DWORD),
                        ("xppm", wintypes.LONG), ("yppm", wintypes.LONG), ("used", wintypes.DWORD),
                        ("imp", wintypes.DWORD)]

        class SIZE(ctypes.Structure):
            _fields_ = [("cx", wintypes.LONG), ("cy", wintypes.LONG)]

        self.BLEND, self.BIH, self.SIZE, self.POINT = BLEND, BIH, SIZE, wintypes.POINT
        u, g = ctypes.windll.user32, ctypes.windll.gdi32
        self.u, self.g = u, g
        u.GetAncestor.argtypes, u.GetAncestor.restype = [c_void_p, ctypes.c_uint], c_void_p
        self._getl = getattr(u, "GetWindowLongPtrW", None) or u.GetWindowLongW
        self._setl = getattr(u, "SetWindowLongPtrW", None) or u.SetWindowLongW
        self._getl.argtypes, self._getl.restype = [c_void_p, ctypes.c_int], ctypes.c_ssize_t
        self._setl.argtypes, self._setl.restype = [c_void_p, ctypes.c_int, ctypes.c_ssize_t], ctypes.c_ssize_t
        g.CreateCompatibleDC.argtypes, g.CreateCompatibleDC.restype = [c_void_p], c_void_p
        g.CreateDIBSection.argtypes = [c_void_p, c_void_p, ctypes.c_uint, ctypes.POINTER(c_void_p), c_void_p, wintypes.DWORD]
        g.CreateDIBSection.restype = c_void_p
        g.SelectObject.argtypes, g.SelectObject.restype = [c_void_p, c_void_p], c_void_p
        g.DeleteObject.argtypes, g.DeleteObject.restype = [c_void_p], wintypes.BOOL
        u.UpdateLayeredWindow.argtypes = [c_void_p, c_void_p, c_void_p, c_void_p, c_void_p, c_void_p, wintypes.COLORREF,
                                          c_void_p, wintypes.DWORD]
        u.UpdateLayeredWindow.restype = wintypes.BOOL
        self.hwnd = None
        self.hdc = None

    def attach(self):
        if self.hwnd:
            return
        self.win.update_idletasks()
        child = self.win.winfo_id()
        hwnd = self.u.GetAncestor(child, 2) or child  # GA_ROOT
        ex = self._getl(hwnd, -20)
        self._setl(hwnd, -20, ex | 0x80000 | 0x80)  # WS_EX_LAYERED | WS_EX_TOOLWINDOW (tidak muncul di Alt+Tab)
        self.hwnd = hwnd
        self.hdc = self.g.CreateCompatibleDC(None)

    def encode(self, frames):  # aman dijalankan di thread latar
        return [premultiplied_bgra(f) for f in frames]

    def build(self, enc, w, h, fps):
        ct = self.ct
        bih = self.BIH(ct.sizeof(self.BIH), w, -h, 1, 32, 0, 0, 0, 0, 0, 0)  # tinggi negatif = top-down
        items = []
        for data in enc:
            bits = ct.c_void_p()
            hbmp = self.g.CreateDIBSection(self.hdc or self.g.CreateCompatibleDC(None), ct.byref(bih), 0,
                                           ct.byref(bits), None, 0)
            ct.memmove(bits, data, len(data))
            items.append(hbmp)
        return Prepared(items, w, h, fps, self)

    def free(self, prep):
        for h in prep.items:
            try:
                self.g.DeleteObject(h)
            except Exception:
                pass
        prep.items = []

    def show(self, prep, idx, alpha=255):
        if not self.hwnd or not prep.items:
            return
        ct = self.ct
        old = self.g.SelectObject(self.hdc, prep.items[idx])
        size, src = self.SIZE(prep.w, prep.h), self.POINT(0, 0)
        blend = self.BLEND(0, 0, alpha, 1)  # AC_SRC_OVER, AC_SRC_ALPHA
        self.u.UpdateLayeredWindow(self.hwnd, None, None, ct.byref(size), self.hdc, ct.byref(src), 0,
                                   ct.byref(blend), 2)  # ULW_ALPHA
        self.g.SelectObject(self.hdc, old)


class CanvasRenderer:
    """Mode kompatibel: Canvas biasa (+ warna kunci transparan di Windows). Tepi sedikit bergerigi."""
    name = "kompatibel"

    def __init__(self, win, colorkey):
        self.win = win
        self.cv = tk.Canvas(win, bg=KEY, highlightthickness=0, bd=0)
        self.cv.pack(fill="both", expand=True)
        self.img = self.cv.create_image(0, 0, anchor="nw")
        if colorkey:
            try:
                win.attributes("-transparentcolor", KEY)
            except tk.TclError:
                pass

    def attach(self):
        pass

    def encode(self, frames):
        out = []
        for im in frames:
            mask = im.getchannel("A").point(lambda v: 255 if v >= 100 else 0)
            bg = Image.new("RGB", im.size, KEY_RGB)
            bg.paste(im.convert("RGB"), (0, 0), mask)
            out.append(bg)
        return out

    def build(self, enc, w, h, fps):
        return Prepared([ImageTk.PhotoImage(i) for i in enc], w, h, fps, self)

    def free(self, prep):
        prep.items = []

    def show(self, prep, idx, alpha=255):
        self.cv.configure(width=prep.w, height=prep.h)
        self.cv.itemconfigure(self.img, image=prep.items[idx])


# ---------- maskot ----------
class Mascot:
    def __init__(self, app):
        self.app, self.root, self.cfg = app, app.root, app.cfg
        self.anims = scan()
        self.state = "idle"
        self.q = queue.Queue()
        self.cache = OrderedDict()
        self.cur = None
        self.cur_key = None
        self.idx = 0
        self.posture, self.playing, self.pending = "stand", None, None
        self.step = 1
        self._click_job = None
        self.visible = False
        self.size = None
        self.pos = None
        self._job = None
        self._loading = None
        self._drag = None
        self._menu_vars = []
        self.win = None
        self.renderer = None
        self._build()
        self.cloud = awan.Awan(self)
        self.root.after(80, self._poll)

    # --- jendela ---
    def _build(self):
        w = tk.Toplevel(self.root)
        w.withdraw()
        w.overrideredirect(True)
        w.title("Hoshicorn maskot")
        w.configure(bg=KEY)
        try:
            w.attributes("-topmost", bool(self.cfg.get("maskot_di_atas", True)))
        except tk.TclError:
            pass
        self.win = w
        self.renderer = None
        if sys.platform == "win32" and self.cfg.get("maskot_mode", "halus") == "halus":
            try:
                self.renderer = LayeredRenderer(w)
            except Exception:
                self.renderer = None
        if self.renderer is None:
            self.renderer = CanvasRenderer(w, colorkey=sys.platform == "win32")
        w.bind("<ButtonPress-1>", self._press)
        w.bind("<B1-Motion>", self._motion)
        w.bind("<ButtonRelease-1>", self._release)
        w.bind("<Double-Button-1>", self._double)
        w.bind("<ButtonPress-3>", self._popup)
        self.cur = None
        self.cur_key = None
        self.size = None

    def rebuild(self):
        """Dipanggil saat mode tampilan diganti."""
        was = self.visible
        self.hide()
        self._free_all()
        self.playing = self.pending = None
        self.posture = "stand"
        try:
            self.win.destroy()
        except tk.TclError:
            pass
        self._build()
        self.request()
        if was:
            self.show()

    def show(self):
        self.visible = True
        self.win.deiconify()
        self.win.update_idletasks()
        self.renderer.attach()
        if self.cur is None:
            self.request()
        else:
            self._draw()
            self._schedule()

    def hide(self):
        self.visible = False
        if getattr(self, "cloud", None):
            self.cloud.hide()
        if self._job:
            self.root.after_cancel(self._job)
            self._job = None
        self.win.withdraw()

    def destroy(self):
        self.hide()
        self._free_all()
        try:
            self.win.destroy()
        except tk.TclError:
            pass

    # --- pemilihan animasi ---
    def height(self):
        try:
            return max(150, min(700, int(self.cfg.get("maskot_tinggi", 400))))
        except (TypeError, ValueError):
            return 400

    def set_state(self, state):
        if state != self.state:
            self.state = state
            self.advance()

    def advance(self):
        if self.playing and self.playing[1]:
            return  # transisi diselesaikan dulu
        pref = self.cfg.get("maskot_anim", "otomatis")
        spec = (pref, False, "stand") if pref in self.anims else next_clip(self.posture, self.state)
        if spec == self.playing:
            self.pending = None
            return
        self.pending = spec
        self.request()

    def request(self):
        spec = self.pending or self.playing
        if spec is None:
            return self.advance()
        name = spec[0] if spec[0] in self.anims else ("diam" if "diam" in self.anims else next(iter(self.anims), None))
        ck = (name, self.height())
        if ck in self.cache:
            self.cache.move_to_end(ck)
            self._apply(ck, self.cache[ck])
        elif self._loading != ck:
            self._loading = ck
            threading.Thread(target=self._worker, args=(ck, self.anims.get(name), self.renderer), daemon=True).start()

    def _worker(self, ck, anim, renderer):
        try:
            frames = load_frames(anim, ck[1]) if anim else load_static(ck[1])
            self.q.put(("ok", ck, renderer, renderer.encode(frames), frames[0].width, frames[0].height,
                        anim.fps if anim else 30))
        except Exception as e:
            self.q.put(("err", ck, renderer, str(e)))

    def _poll(self):
        try:
            while True:
                kind, ck, renderer, *rest = self.q.get_nowait()
                if ck == self._loading:
                    self._loading = None
                if renderer is not self.renderer:
                    continue
                if kind == "err":
                    if ck[0] is not None:  # animasi rusak -> coba gambar statis
                        self.anims.pop(ck[0], None)
                        self.request()
                    continue
                enc, w, h, fps = rest
                prep = renderer.build(enc, w, h, fps)
                self.cache[ck] = prep
                # batasi memori sekitar 220 MB; yang paling lama tidak dipakai dibuang
                for k in list(self.cache):
                    if sum(p.n * p.w * p.h * 4 for p in self.cache.values()) <= 220_000_000:
                        break
                    if k != ck and self.cache[k] is not self.cur:
                        self.cache.pop(k).free()
                self.request()
        except queue.Empty:
            pass
        self.root.after(80, self._poll)

    def _free_all(self):
        for p in self.cache.values():
            try:
                p.free()
            except Exception:
                pass
        self.cache.clear()
        self.cur = None
        self.cur_key = None

    # --- menggambar & animasi ---
    def _apply(self, ck, prep):
        baru = self.pending is not None
        if baru:
            self.playing, self.pending = self.pending, None
            if not self.playing[1]:
                self.posture = self.playing[2]
        if baru or self.cur is None or ck != self.cur_key:
            self.cur_key, self.cur, self.step = ck, prep, 1
            self.idx = prep.n * 3 // 4 if self.playing[0] == "tidur" and not self.playing[1] else 0
            self._set_size(prep.w, prep.h)
        if self.visible:
            self._draw()
            self._schedule()

    def _draw(self):
        if self.cur is not None and self.cur.items:
            self.renderer.show(self.cur, self.idx % self.cur.n)

    def _schedule(self):
        if self._job:
            self.root.after_cancel(self._job)
            self._job = None
        if self.visible and self.cur is not None:
            self._job = self.root.after(max(1, int(1000 / self.cur.fps)), self._tick)

    def _tick(self):
        self._job = None
        if not self.visible or self.cur is None or self.playing is None:
            return
        t0 = time.perf_counter()
        name, once, after = self.playing
        n = self.cur.n
        if once and self.idx >= n - 1:  # transisi selesai
            self.posture, self.playing = after, None
            self.advance()
            if self.playing is None:
                return  # tahan frame terakhir sampai animasi berikut termuat
        elif name == "tidur" and not once:  # napas tidur: bolak-balik di seperempat terakhir
            if not n * 3 // 4 <= self.idx + self.step < n:
                self.step = -self.step
            self.idx += self.step
        else:
            self.idx = (self.idx + 1) % n
        self._draw()
        delay = max(1, int(1000 / self.cur.fps - (time.perf_counter() - t0) * 1000))
        if self._job is None:
            self._job = self.root.after(delay, self._tick)

    # --- posisi ---
    def _bounds(self):
        r = self.root
        return r.winfo_vrootx(), r.winfo_vrooty(), r.winfo_vrootx() + r.winfo_vrootwidth(), \
            r.winfo_vrooty() + r.winfo_vrootheight()

    def _clamp(self, x, y, w, h):
        L, T, R, B = self._bounds()
        return int(min(max(x, L - w + 60), R - 60)), int(min(max(y, T), B - 60))

    def _set_size(self, w, h):
        cx, by = self.cfg.get("maskot_x"), self.cfg.get("maskot_y")
        if self.size is not None and self.pos is not None:  # ukuran berubah: tahan titik tengah-bawah
            ow, oh = self.size
            x, y = self.pos[0] + ow / 2 - w / 2, self.pos[1] + oh - h
        elif cx is not None and by is not None:
            x, y = cx - w / 2, by - h
        else:  # awal: pojok kiri-bawah di atas taskbar
            L, T, R, B = work_area(self.root)
            x, y = L + 16, B - h - 8
        self.size = (w, h)
        self.pos = self._clamp(x, y, w, h)
        self.win.geometry(f"{w}x{h}+{self.pos[0]}+{self.pos[1]}")
        if getattr(self, "cloud", None):
            self.cloud.follow()

    def _press(self, e):
        self._drag = (e.x_root - self.win.winfo_x(), e.y_root - self.win.winfo_y())
        self._start = (e.x_root, e.y_root)
        self._moved = False

    def _motion(self, e):
        if not self._drag:
            return
        if not self._moved and abs(e.x_root - self._start[0]) + abs(e.y_root - self._start[1]) < 6:
            return
        self._moved = True
        x, y = e.x_root - self._drag[0], e.y_root - self._drag[1]
        self.pos = (x, y)
        self.win.geometry(f"+{x}+{y}")
        self.cloud.follow()

    def _release(self, e):
        if not self._drag or not self.size:
            return
        self._drag = None
        if not self._moved:  # klik kiri biasa -> pop up awan
            self._click_job = self.root.after(250, self.cloud.toggle)
            return
        self.pos = self._clamp(self.pos[0], self.pos[1], *self.size)
        self.win.geometry(f"+{self.pos[0]}+{self.pos[1]}")
        self.cfg["maskot_x"] = int(self.pos[0] + self.size[0] / 2)
        self.cfg["maskot_y"] = int(self.pos[1] + self.size[1])
        core.save_config(self.cfg)

    def _double(self, e):
        if self._click_job:
            self.root.after_cancel(self._click_job)
        self.cloud.hide()
        self.app.show_chat()

    # --- menu klik kanan ---
    def _popup(self, e):
        m = tk.Menu(self.win, tearoff=0)
        self._menu_vars = []
        if self.app.busy or self.cloud.paging:
            m.add_command(label="■ Berhenti", command=self.app.stop_all)
            m.add_separator()
        m.add_command(label="Tanya (pop up awan)", command=self.cloud.show)
        m.add_command(label="Buka chat", command=self.app.show_chat)
        m.add_separator()

        sz = tk.Menu(m, tearoff=0)
        v_sz = tk.IntVar(value=self.height())
        for name, h in SIZES:
            sz.add_radiobutton(label=f"{name} ({h}px)", variable=v_sz, value=h, command=lambda h=h: self.set_height(h))
        m.add_cascade(label="Ukuran", menu=sz)

        an = tk.Menu(m, tearoff=0)
        v_an = tk.StringVar(value=self.cfg.get("maskot_anim", "otomatis"))
        an.add_radiobutton(label="Otomatis (sesuai kegiatan AI)", variable=v_an, value="otomatis",
                           command=lambda: self.set_anim("otomatis"))
        for s in sorted(self.anims):
            an.add_radiobutton(label=s.capitalize(), variable=v_an, value=s, command=lambda s=s: self.set_anim(s))
        m.add_cascade(label="Animasi", menu=an)

        v_top = tk.BooleanVar(value=bool(self.cfg.get("maskot_di_atas", True)))
        m.add_checkbutton(label="Selalu di atas jendela lain", variable=v_top, command=lambda: self.set_topmost(v_top.get()))
        m.add_command(label="Mode sembunyi", command=lambda: self.app.set_sembunyi(True))
        m.add_command(label="Sembunyikan maskot", command=self.hide_by_user)
        m.add_separator()
        m.add_command(label="Tutup aplikasi", command=self.app.quit_now)
        self._menu_vars = [v_sz, v_an, v_top]
        try:
            self.win.focus_force()
            m.tk_popup(e.x_root, e.y_root)
        finally:
            m.grab_release()

    def set_height(self, h):
        self.cfg["maskot_tinggi"] = h
        core.save_config(self.cfg)
        self.request()

    def set_anim(self, name):
        self.cfg["maskot_anim"] = name
        core.save_config(self.cfg)
        self.playing = None
        self.posture = "stand"
        self.advance()

    def set_topmost(self, v):
        self.cfg["maskot_di_atas"] = bool(v)
        core.save_config(self.cfg)
        try:
            self.win.attributes("-topmost", bool(v))
        except tk.TclError:
            pass

    def work_area(self):
        return work_area(self.root)

    def hide_by_user(self):
        self.cfg["maskot_tampil"] = False
        core.save_config(self.cfg)
        self.hide()
        self.app.append("(maskot disembunyikan; nyalakan lagi di Pengaturan > Umum)\n", "sys")
