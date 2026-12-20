# AI Lokal (aplikasi desktop)

Aplikasi chat AI yang berjalan di laptop sendiri. Pemasangan pertama otomatis memasang Ollama dan mengunduh model AI.

## Cara membuat installer (AILokal-Setup.exe)
**Opsi A, tanpa install apa pun di laptop (GitHub gratis):**
1. Buat repository baru di github.com, unggah seluruh isi folder ini (termasuk folder `.github`).
2. Buka tab *Actions* > *Build installer Windows* > *Run workflow*.
3. Setelah selesai (~5 menit), unduh `AILokal-Setup` dari bagian *Artifacts*.

**Opsi B, build di laptop Windows:** pasang Python 3.10+ dan Inno Setup 6, lalu jalankan `build.bat`.
Hasil: `output\AILokal-Setup.exe`.

## Cara pakai
Klik dua kali `AILokal-Setup.exe` > Next > Install. Centang "Jalankan AI otomatis saat laptop menyala" agar AI
menyapa "Selamat datang kembali" tiap laptop hidup. Saat pertama dibuka, aplikasi mengunduh Ollama dan model
(butuh internet dan sekitar 3 GB). Setelah itu bisa dipakai offline.

Data pengguna (config, ingatan) tersimpan di `%APPDATA%\AILokal`.
