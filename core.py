"""Logika inti AI Lokal: Ollama, pencarian web, konfigurasi, memori."""
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

import requests

OLLAMA = "http://localhost:11434"
OLLAMA_WIN_URL = "https://ollama.com/download/OllamaSetup.exe"


# ---------- lokasi file ----------
def resource_dir():
    return Path(getattr(sys, "_MEIPASS", Path(__file__).parent))


def data_dir():
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", Path.home()))
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path.home() / ".local" / "share"
    d = base / "AILokal"
    d.mkdir(parents=True, exist_ok=True)
    return d


CONFIG_PATH = data_dir() / "config.json"
MEMORY_PATH = data_dir() / "memori.json"
NOTES_PATH = data_dir() / "catatan.txt"


def load_config():
    default = json.loads((resource_dir() / "default_config.json").read_text(encoding="utf-8"))
    try:
        user = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except Exception:
        user = {}
    default.update(user)
    return default


def save_config(cfg):
    CONFIG_PATH.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")


def load_memory():
    try:
        return json.loads(MEMORY_PATH.read_text(encoding="utf-8"))
    except Exception:
        return []


def save_memory(history):
    MEMORY_PATH.write_text(json.dumps(history[-30:], ensure_ascii=False, indent=1), encoding="utf-8")


# ---------- jaringan ----------
def online():
    try:
        socket.create_connection(("1.1.1.1", 53), timeout=2).close()
        return True
    except OSError:
        return False


# ---------- Ollama ----------
def find_ollama():
    p = shutil.which("ollama")
    if p:
        return p
    cands = []
    if sys.platform == "win32":
        cands.append(Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama.exe")
    elif sys.platform == "darwin":
        cands.append(Path("/Applications/Ollama.app/Contents/Resources/ollama"))
    for c in cands:
        if c.exists():
            return str(c)
    return None


def ollama_up():
    try:
        return requests.get(OLLAMA, timeout=2).status_code == 200
    except requests.RequestException:
        return False


def install_ollama(cb):
    """Unduh & pasang Ollama secara senyap (Windows). cb(teks, pecahan 0-1 atau None)."""
    if sys.platform != "win32":
        raise RuntimeError("Pasang Ollama manual dari https://ollama.com lalu buka ulang aplikasi.")
    dest = Path(tempfile.gettempdir()) / "OllamaSetup.exe"
    with requests.get(OLLAMA_WIN_URL, stream=True, timeout=30) as r:
        r.raise_for_status()
        total = int(r.headers.get("content-length", 0))
        done = 0
        with open(dest, "wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
                done += len(chunk)
                cb(f"Mengunduh mesin AI (Ollama)... {done // 1048576} MB", done / total if total else None)
    cb("Memasang mesin AI, mohon tunggu...", None)
    subprocess.run([str(dest), "/SILENT", "/NORESTART"], check=True)
    for _ in range(60):
        if find_ollama():
            return
        time.sleep(1)
    raise RuntimeError("Pemasangan Ollama gagal.")


def ensure_ollama():
    if ollama_up():
        return True
    exe = find_ollama()
    if not exe:
        return False
    flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    subprocess.Popen([exe, "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags)
    for _ in range(40):
        if ollama_up():
            return True
        time.sleep(1)
    return False


def daftar_model():
    try:
        return [m["name"] for m in requests.get(f"{OLLAMA}/api/tags", timeout=5).json().get("models", [])]
    except Exception:
        return []


def model_tersedia(model):
    return any(n == model or n.startswith(model + ":") for n in daftar_model())


def pull_model(model, cb):
    with requests.post(f"{OLLAMA}/api/pull", json={"model": model, "name": model, "stream": True},
                       stream=True, timeout=None) as r:
        r.raise_for_status()
        for line in r.iter_lines():
            if not line:
                continue
            d = json.loads(line)
            if "error" in d:
                raise RuntimeError(d["error"])
            total, comp = d.get("total"), d.get("completed")
            frac = comp / total if total and comp is not None else None
            cb("Mengunduh otak AI (sekali saja)... " + (f"{int(frac * 100)}%" if frac is not None else d.get("status", "")), frac)


# ---------- pencarian web ----------
def cari_web(query, n=5):
    try:
        try:
            from ddgs import DDGS
        except ImportError:
            from duckduckgo_search import DDGS
        hasil = DDGS().text(query, max_results=n)
        return [{"judul": h.get("title", ""), "isi": h.get("body", ""), "url": h.get("href", "")} for h in hasil]
    except Exception:
        return []


def format_hasil(hasil):
    return "\n".join(f"[{i}] {h['judul']}\n{h['isi']}\nSumber: {h['url']}" for i, h in enumerate(hasil, 1))


# ---------- model ----------
def stream_chat(messages, cfg, think):
    payload = {"model": cfg["model"], "messages": messages, "stream": True}
    if think:
        payload["think"] = True
    r = requests.post(f"{OLLAMA}/api/chat", json=payload, stream=True, timeout=600)
    if r.status_code == 400 and think:
        payload.pop("think")
        r = requests.post(f"{OLLAMA}/api/chat", json=payload, stream=True, timeout=600)
    r.raise_for_status()
    for line in r.iter_lines():
        if not line:
            continue
        msg = json.loads(line).get("message", {})
        if msg.get("thinking"):
            yield "pikir", msg["thinking"]
        if msg.get("content"):
            yield "jawab", msg["content"]


def tanya_singkat(prompt, cfg):
    payload = {"model": cfg["model"], "stream": False, "think": False,
               "messages": [{"role": "user", "content": prompt}]}
    try:
        r = requests.post(f"{OLLAMA}/api/chat", json=payload, timeout=120)
        if r.status_code == 400:
            payload.pop("think")
            r = requests.post(f"{OLLAMA}/api/chat", json=payload, timeout=120)
        return r.json()["message"]["content"].strip()
    except Exception:
        return "TIDAK"


def perlu_cari(teks, cfg):
    prompt = (
        "Tentukan apakah pertanyaan berikut butuh informasi terbaru/fakta dari internet "
        "(berita, harga, cuaca, versi software, kejadian terkini, fakta spesifik).\n"
        "Jika YA, balas HANYA: CARI: <kata kunci pencarian singkat>\n"
        "Jika TIDAK (obrolan, opini, matematika, coding umum, pengetahuan umum), balas HANYA: TIDAK\n\n"
        f"Pertanyaan: {teks}"
    )
    jawab = tanya_singkat(prompt, cfg)
    if "CARI:" in jawab.upper():
        return jawab.split(":", 1)[1].strip().strip('"')
    return None


def system_prompt(cfg, mode_online):
    status = ("Kamu sedang ONLINE dan bisa memakai hasil pencarian web jika diberikan."
              if mode_online else
              "Kamu sedang OFFLINE. Jawab dari pengetahuan sendiri dan beri tahu jika info mungkin sudah usang.")
    pengguna = f"Nama pengguna: {cfg['nama_pengguna']}.\n" if cfg.get("nama_pengguna") else ""
    return (f"{cfg['persona']}\n\n{pengguna}Waktu sekarang: {datetime.now():%A, %d %B %Y %H:%M}.\n{status}\n"
            "Jika memakai hasil pencarian, sebutkan sumbernya secara singkat.")
