"""Pemeriksaan keamanan & anomali laptop (hanya MEMBACA, tidak mengubah apa pun).
Ini pelengkap Windows Defender, bukan pengganti antivirus."""
import ipaddress
import json
import re
import subprocess
import sys
import time
from datetime import datetime

import core

try:
    import psutil
except Exception:  # pragma: no cover
    psutil = None

WIN = sys.platform == "win32"
NOWIN = subprocess.CREATE_NO_WINDOW if WIN else 0
STATE_PATH = core.data_dir() / "security_state.json"

SUSP_DIRS = ("\\temp\\", "\\users\\public\\", "\\downloads\\", "\\$recycle.bin\\", "\\appdata\\local\\temp\\")
SYS_NAMES = {"svchost.exe", "lsass.exe", "csrss.exe", "winlogon.exe", "services.exe", "smss.exe", "wininit.exe"}
IGN_CPU = {"system idle process", "system", "ollama.exe", "ollama app.exe", "ailokal.exe", "ollama_llama_server.exe",
           "msmpeng.exe"}
BIG_NET = {"chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe", "steam.exe", "discord.exe",
           "spotify.exe", "onedrive.exe", "teams.exe", "ms-teams.exe", "ollama.exe", "qbittorrent.exe"}
RISKY_PORTS = {21: "FTP", 23: "Telnet", 3389: "Remote Desktop", 5900: "VNC", 5985: "WinRM", 4444: "port backdoor umum",
               1337: "port umum malware", 31337: "port umum malware", 6667: "IRC (sering dipakai botnet)"}
SUSP_CMD = re.compile(r"(?i)(\\temp\\|\\users\\public\\|\\downloads\\|-enc\b|-encodedcommand|wscript|cscript|mshta|"
                      r"powershell.*-w(indowstyle)?\s+hidden)")

CHECKLIST = """SARAN MENINGKATKAN KEAMANAN LAPTOP
1. Windows Update: selalu terpasang (Settings > Windows Update). Sebagian besar serangan memakai celah lama.
2. Windows Security: pastikan Perlindungan real-time, Firewall, dan Perlindungan berbasis cloud aktif.
3. Akun harian jangan Administrator. Buat akun admin terpisah; pakai akun biasa untuk sehari-hari.
4. Aktifkan BitLocker / Device Encryption agar data aman kalau laptop hilang.
5. Password manager + 2FA (aplikasi authenticator, bukan SMS) untuk email, bank, dan media sosial.
6. Jangan jalankan .exe/.zip/.bat dari sumber tak jelas (crack, mod, cheat, game bajakan = sumber malware nomor satu).
7. Matikan Remote Desktop & berbagi file jika tidak dipakai.
8. Backup 3-2-1: data penting di 2 tempat berbeda + 1 offline (hard disk eksternal yang dicabut setelah backup).
9. Browser: pasang uBlock Origin; hati-hati ekstensi, dan jangan simpan password di browser tanpa master password.
10. Jangan klik link dari DM/email yang mendesak ("akun diblokir", "kamu menang"). Buka situs resminya langsung.
11. Jangan pakai WiFi publik untuk login penting tanpa VPN tepercaya.
Catatan: aplikasi ini hanya membaca status laptop; ia tidak menghapus atau mengubah apa pun."""


def F(level, key, text):
    return {"level": level, "key": key, "text": text}


# ---------- util ----------
def _ps(cmd, timeout=40):
    if not WIN:
        return ""
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", cmd],
                           capture_output=True, text=True, timeout=timeout, creationflags=NOWIN,
                           encoding="utf-8", errors="replace")
        return r.stdout.strip()
    except Exception:
        return ""


def _pj(cmd, timeout=40):
    out = _ps(cmd, timeout)
    try:
        return json.loads(out) if out else None
    except ValueError:
        return None


def _list(x):
    return [] if x is None else (x if isinstance(x, list) else [x])


def _susp_path(p):
    p = (p or "").lower()
    return any(d in p for d in SUSP_DIRS)


# ---------- pemeriksaan ----------
def check_defender():
    d = _pj("Get-MpComputerStatus | Select-Object AMServiceEnabled,AntivirusEnabled,RealTimeProtectionEnabled,"
            "AntivirusSignatureAge,QuickScanAge | ConvertTo-Json")
    if not isinstance(d, dict):
        return [F("info", "def:na", "Status Windows Defender tidak terbaca (mungkin antivirus lain yang aktif).")]
    out = []
    if d.get("RealTimeProtectionEnabled"):
        out.append(F("ok", "def:rt", "Perlindungan real-time Windows Defender aktif."))
    else:
        out.append(F("bad", "def:rt", "Perlindungan real-time Windows Defender MATI. Nyalakan di Windows Security."))
    age = d.get("AntivirusSignatureAge")
    if isinstance(age, int) and age > 7:
        out.append(F("warn", "def:sig", f"Database virus Defender sudah {age} hari tidak diperbarui."))
    qs = d.get("QuickScanAge")
    if isinstance(qs, int):
        if qs > 4_000_000_000:
            out.append(F("info", "def:qs", "Defender belum pernah menjalankan Quick Scan."))
        elif qs > 14:
            out.append(F("info", "def:qs", f"Quick Scan terakhir {qs} hari lalu."))
    return out


def check_threats():
    det = _list(_pj("Get-MpThreatDetection | Sort-Object InitialDetectionTime -Descending | Select-Object -First 5 "
                    "ThreatID,@{n='Waktu';e={$_.InitialDetectionTime.ToString('yyyy-MM-dd HH:mm')}},"
                    "@{n='Res';e={($_.Resources -join '; ')}} | ConvertTo-Json"))
    names = {}
    for t in _list(_pj("Get-MpThreat | Select-Object ThreatID,ThreatName | ConvertTo-Json")):
        if isinstance(t, dict):
            names[t.get("ThreatID")] = t.get("ThreatName")
    out = []
    for x in det:
        if isinstance(x, dict):
            nama = names.get(x.get("ThreatID"), f"ID {x.get('ThreatID')}")
            out.append(F("warn", f"thr:{x.get('ThreatID')}:{x.get('Waktu')}",
                         f"Defender mendeteksi '{nama}' ({x.get('Waktu')}): {str(x.get('Res'))[:140]}"))
    return out


def check_system():
    out = []
    fw = [x for x in _list(_pj("Get-NetFirewallProfile | Select-Object Name,@{n='On';e={$_.Enabled.ToString()}} "
                              "| ConvertTo-Json")) if isinstance(x, dict)]
    if fw:
        off = [x.get("Name") for x in fw if str(x.get("On")).lower() != "true"]
        out.append(F("bad", "fw:off", "Firewall MATI untuk profil: " + ", ".join(off)) if off
                   else F("ok", "fw:on", "Firewall Windows aktif."))
    if _ps(r"(Get-ItemProperty 'HKLM:\System\CurrentControlSet\Control\Terminal Server' "
           r"-ErrorAction SilentlyContinue).fDenyTSConnections") == "0":
        out.append(F("warn", "rdp:on", "Remote Desktop AKTIF. Matikan jika tidak dipakai (sering jadi pintu masuk peretas)."))
    if _ps(r"(Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System' "
           r"-ErrorAction SilentlyContinue).EnableLUA") == "0":
        out.append(F("bad", "uac:off", "UAC dimatikan. Nyalakan kembali agar program tak bisa jadi admin diam-diam."))
    upd = _ps("(Get-HotFix | Where-Object InstalledOn | Sort-Object InstalledOn -Descending | "
              "Select-Object -First 1).InstalledOn.ToString('yyyy-MM-dd')", timeout=60)
    try:
        hari = (datetime.now() - datetime.strptime(upd, "%Y-%m-%d")).days
        out.append(F("warn", "upd:old", f"Update keamanan Windows terakhir {hari} hari lalu. Jalankan Windows Update.")
                   if hari > 60 else F("ok", "upd:ok", f"Update Windows terakhir {hari} hari lalu."))
    except ValueError:
        pass
    return out


def startup_entries():
    ps = (r"$r = foreach($k in 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run',"
          r"'HKLM:\Software\Microsoft\Windows\CurrentVersion\Run'){ if(Test-Path $k){ $p=Get-ItemProperty $k; "
          r"foreach($n in $p.PSObject.Properties){ if($n.Name -notlike 'PS*'){ "
          r"[pscustomobject]@{Name=$n.Name;Value=[string]$n.Value} } } } }; $r | ConvertTo-Json")
    return [x for x in _list(_pj(ps)) if isinstance(x, dict)]


def check_startup(baseline=None):
    ent = startup_entries()
    out = []
    for e in ent:
        k = f"{e.get('Name')}|{e.get('Value')}"
        if SUSP_CMD.search(e.get("Value", "")):
            out.append(F("warn", f"start:susp:{k}", f"Program startup mencurigakan: {e.get('Name')} -> {e.get('Value')[:120]}"))
        elif baseline is not None and k not in baseline:
            out.append(F("warn", f"start:new:{k}", f"Program BARU ditambahkan ke startup: {e.get('Name')} -> {e.get('Value')[:120]}"))
    if ent and baseline is None:
        out.append(F("info", "start:list", f"{len(ent)} program berjalan otomatis saat login: " +
                     ", ".join(str(e.get("Name")) for e in ent[:15])))
    return out, [f"{e.get('Name')}|{e.get('Value')}" for e in ent]


def check_procs(cpu=True):
    if not psutil:
        return []
    out = []
    procs = list(psutil.process_iter(["pid", "name", "exe"]))
    for p in procs:
        exe = (p.info.get("exe") or "")
        name = (p.info.get("name") or "").lower()
        if WIN and name in SYS_NAMES and exe and not exe.lower().startswith("c:\\windows\\system32"):
            out.append(F("bad", f"proc:fake:{name}|{exe}",
                         f"Proses '{name}' berjalan dari lokasi tidak wajar ({exe}). Bisa jadi malware yang menyamar."))
        elif _susp_path(exe):
            out.append(F("warn", f"proc:susp:{name}|{exe}", f"Program berjalan dari folder berisiko: {name} ({exe})"))
    if cpu:
        for p in procs:
            try:
                p.cpu_percent(None)
            except Exception:
                pass
        time.sleep(1.0)
        n = psutil.cpu_count() or 1
        for p in procs:
            try:
                c = p.cpu_percent(None) / n
                nm = (p.info.get("name") or "").lower()
                if c > 60 and nm not in IGN_CPU:
                    out.append(F("warn", f"cpu:{nm}", f"'{nm}' memakai CPU tinggi (~{c:.0f}%). Wajar jika sedang game/render; "
                                                      "mencurigakan jika kamu tidak menjalankan apa-apa."))
            except Exception:
                pass
        ram = psutil.virtual_memory().percent
        if ram > 90:
            out.append(F("warn", "ram:high", f"RAM terpakai {ram:.0f}%."))
    return out


def check_network():
    if not psutil:
        return []
    out = []
    try:
        conns = psutil.net_connections(kind="inet")
    except Exception:
        return []
    per = {}
    for c in conns:
        try:
            pname = psutil.Process(c.pid).name().lower() if c.pid else "?"
            pexe = psutil.Process(c.pid).exe() if c.pid else ""
        except Exception:
            pname, pexe = "?", ""
        if c.status == "LISTEN" and c.laddr and c.laddr.ip in ("0.0.0.0", "::") and c.laddr.port in RISKY_PORTS:
            out.append(F("warn", f"port:{c.laddr.port}:{pname}",
                         f"Port {c.laddr.port} ({RISKY_PORTS[c.laddr.port]}) terbuka untuk jaringan oleh '{pname}'."))
        if c.status == "ESTABLISHED" and c.raddr:
            try:
                ip = ipaddress.ip_address(c.raddr.ip)
                if ip.is_private or ip.is_loopback or ip.is_link_local:
                    continue
            except ValueError:
                continue
            per.setdefault((pname, pexe), 0)
            per[(pname, pexe)] += 1
    for (n, exe), cnt in per.items():
        if _susp_path(exe):
            out.append(F("warn", f"net:susp:{n}|{exe}", f"'{n}' dari folder berisiko sedang terhubung ke internet ({cnt} koneksi)."))
        elif cnt > 100 and n not in BIG_NET:
            out.append(F("warn", f"net:many:{n}", f"'{n}' membuka {cnt} koneksi internet sekaligus (tidak biasa)."))
    return out


def check_hosts():
    p = r"C:\Windows\System32\drivers\etc\hosts"
    try:
        lines = [l.strip() for l in open(p, encoding="utf-8", errors="ignore") if l.strip() and not l.strip().startswith("#")]
    except OSError:
        return []
    bad = [l for l in lines if re.search(r"(?i)google|microsoft|windowsupdate|bank|paypal|facebook|kaspersky|avast|"
                                         r"malwarebytes|defender|eset|norton", l)]
    return [F("warn", "hosts:" + l, f"File hosts mengalihkan situs penting: '{l[:100]}' (teknik malware untuk memblokir/menyamar).")
            for l in bad]


# ---------- gabungan ----------
def full_check():
    f = []
    f += check_defender() + check_threats() + check_system()
    s, _ = check_startup(None)
    f += s + check_procs(cpu=True) + check_network() + check_hosts()
    if not WIN:
        f.insert(0, F("info", "os", "Sistem bukan Windows: hanya pemeriksaan proses & jaringan yang tersedia."))
    return f


def _load_state():
    try:
        return json.loads(STATE_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def quick_check():
    """Pemeriksaan ringan berkala. Hanya mengembalikan temuan warn/bad yang BARU."""
    st = _load_state()
    first = not st.get("init")
    f = check_procs(cpu=False) + check_threats() + check_network() + check_hosts()
    s, keys = check_startup(set(st.get("startup", [])) if not first else None)
    f += [x for x in s if x["level"] != "info"]
    f = [x for x in f if x["level"] in ("warn", "bad")]
    seen = set(st.get("seen", []))
    baru = [x for x in f if x["key"] not in seen]
    st.update(init=True, seen=sorted(seen | {x["key"] for x in f})[-500:],
              startup=sorted(set(st.get("startup", [])) | set(keys))[-300:])
    try:
        STATE_PATH.write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass
    return [] if first else baru


def scan_defender():
    """Quick Scan Windows Defender (bisa beberapa menit). Mengembalikan teks hasil."""
    if not WIN:
        return "Scan Defender hanya tersedia di Windows."
    _ps("Start-MpScan -ScanType QuickScan", timeout=3600)
    t = check_threats()
    return "Scan selesai. " + ("Temuan:\n" + "\n".join(x["text"] for x in t) if t else "Tidak ada ancaman terdeteksi.")


def format_report(findings):
    ikon = {"bad": "🔴 BAHAYA", "warn": "🟠 PERLU DICEK", "info": "🔵 INFO", "ok": "🟢 AMAN"}
    out = []
    for lv in ("bad", "warn", "info", "ok"):
        items = [x["text"] for x in findings if x["level"] == lv]
        if items:
            out.append(ikon[lv] + "\n" + "\n".join("  • " + t for t in items))
    return "\n\n".join(out) if out else "Tidak ada temuan."
