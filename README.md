# AI Lokal v1.1

## Fitur
- Chat lokal (Ollama), mode respons Cepat / Seimbang / Pintar, kepribadian dan sapaan bisa diatur
- Cari internet otomatis saat online, tetap jalan saat offline
- **Lihat layar**: centang "Lihat layar" atau ketik "lihat layar ku" (screenshot hanya di memori, tidak disimpan)
- **Keamanan**: menu "Keamanan" (periksa laptop, scan Defender, saran) dan pemantau otomatis (Pengaturan > Keamanan)
- **Tidur / bangun / tutup**: "selamat tidur" / "bangun" / "matikan diri" (kata-katanya bisa diubah)
- **Skill**: Pengaturan > Skill, atau ketik `ingat: ...` di chat
- **Otak cloud**: pilih Claude / Gemini / ChatGPT di dropdown atas (butuh API key, Pengaturan > Cloud)

## Catatan v1.3.0 (maskot desktop & ikon baru)
- **Ikon baru** (chibi Hoshicorn) untuk aplikasi, taskbar, dan shortcut desktop. Jika ikon lama masih tampil, itu cache Windows:
  hapus shortcut lama, pasang ulang, atau mulai ulang Explorer.
- **Maskot di desktop**: karakter animasi transparan, selalu di atas, bisa digeser (posisi diingat). Klik kanan untuk menu:
  Buka chat, Ukuran (Kecil/Sedang/Besar), Animasi, Selalu di atas, Sembunyikan maskot, Tutup aplikasi. Klik dua kali = buka chat.
- Tombol **X** pada jendela chat kini hanya menyembunyikan chat bila maskot tampil (aplikasi tetap jalan). Tutup penuh lewat
  menu klik kanan maskot atau ketik "matikan diri". Maskot bisa dimatikan di Pengaturan > Umum.
- Maskot mengikuti kegiatan AI: `idle` saat diam, `berpikir` saat memproses, `bicara` saat menjawab, `tidur` saat mode tidur.
  Animasi yang belum ada otomatis diganti animasi terdekat (sekarang baru `berpikir`, jadi dipakai untuk semuanya).
- **Menambah animasi baru tanpa build ulang**: taruh file .zip animasi (tanpa dibongkar) di `%APPDATA%\AILokal\animasi\`
  lalu buka ulang aplikasi. Isi zip: frame PNG transparan bernama `<nama>_<nomor>.png` (mis. `senang_000.png`) di dalam folder `frames/`,
  dan `metadata.json` berisi `{"fps": 30}`. Nama sebelum garis bawah = nama animasi: `idle`, `berpikir`, `bicara`, `tidur` dipakai
  otomatis, nama lain (mis. `senang`) bisa dipilih dari menu klik kanan > Animasi.
- Mode tampilan maskot: **halus** (transparan penuh, khusus Windows) atau **kompatibel** (jika maskot tidak muncul/berkedip).

## Catatan v1.2.0 (tampilan Hoshicorn)
- Tampilan baru bertema Capricorn Celestial Midnight: balon chat (AI kiri, kamu kanan), header berlatar bintang, tombol bulat,
  lencana Online, dan jendela Pengaturan 5 tab. Teks di balon bisa diblok dan disalin.
- Aset dari template ada di folder `assets/`; warna dan font di `theme.json`. Ganti file di `assets/` (nama sama) untuk mengganti logo.
- Nama AI bawaan untuk instalasi baru: Hoshicorn (pengaturanmu yang lama tidak ditimpa).

## Catatan v1.1.1
- Perbaikan: proses berpikir model tidak lagi tampil di jawaban. Model bawaan kini `qwen3:4b-instruct` (tanpa berpikir, lebih cepat);
  mode "pintar" memakai `qwen3:4b-thinking`. Model baru diunduh otomatis saat pertama dibuka.
- Baru: tombol **Berhenti** (tombol Kirim berubah jadi merah saat AI bekerja) atau tekan **Esc**.

## Membuat installer
- GitHub Actions: unggah folder ini ke repository, jalankan workflow "Build installer Windows", unduh `AILokal-Setup`.
- Atau di Windows: pasang Python + Inno Setup 6, jalankan `build.bat` -> `output\AILokal-Setup.exe`.

## Memperbarui aplikasi (tanpa menghapus apa pun)
1. Ganti file kode dengan versi baru, naikkan `AppVersion` di `installer.iss` (mis. 1.1.0 -> 1.2.0).
2. Bangun installer baru (langkah di atas).
3. Jalankan `AILokal-Setup.exe` yang baru DI ATAS yang lama. Tidak perlu uninstall. Installer menutup aplikasi
   yang sedang jalan lalu menimpa file programnya.
Pengaturan, ingatan, skill, dan API key tersimpan di `%APPDATA%\AILokal` sehingga tidak ikut terhapus.
Pengaturan baru dari versi baru ditambahkan otomatis tanpa menimpa pilihanmu.
Model AI di Ollama juga tidak terhapus (diperbarui terpisah dengan `ollama pull <nama-model>`).
