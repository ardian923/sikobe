# SIKOBE

SIKOBE adalah aplikasi pengelolaan kurikulum dan capaian pembelajaran berbasis Django, HTMX, serta SQLite. Antarmuka menggunakan Tailwind/DaisyUI melalui CDN.

> **Status: pengembangan dan uji coba.** Jangan gunakan untuk data mahasiswa nyata atau produksi sebelum keamanan, hak akses, alur pengguna, ekspor, dan integrasi AI ditinjau dan diuji lebih lanjut. Konfigurasi bawaan menggunakan `DEBUG = True` dan `SECRET_KEY` contoh. Bantuan AI perlu diuji dengan penyedia dan API nyata sebelum digunakan. Lihat [panduan AI](docs/PENGGUNAAN_AI.md).

## Struktur data

- Kurikulum memiliki CPL, mata kuliah, dan periode perkuliahan. CPL yang dibebankan ke mata kuliah berlaku pada semua periode dalam kurikulum.
- Satu RPS menghubungkan satu mata kuliah dan satu periode. Deskripsi, CPMK, Sub-CPMK, asesmen, dan pertemuan dikelola pada RPS. RPS dapat disalin ke periode lain tanpa menyalin kelas atau nilai.
- Kelas paralel pada RPS yang sama berbagi rencana pembelajaran, tetapi mahasiswa, nilai, dan portofolio dikelola per kelas.

## Menjalankan pada database baru

Gunakan Python 3.12 dan ekstrak proyek ke folder terpisah. Buka terminal di folder `sikobe` yang berisi `manage.py`.

```bash
python -m venv .venv
```

Aktifkan environment: pada Linux/macOS jalankan `source .venv/bin/activate`; pada Windows PowerShell jalankan `.\.venv\Scripts\Activate.ps1`. Lalu:

```bash
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Buka `http://127.0.0.1:8000/`; admin tersedia di `/admin/`. Untuk database kosong, migrasi yang disertakan membuat `db.sqlite3` dan tabel yang diperlukan. Tidak perlu menjalankan `makemigrations` hanya untuk memasang proyek ini. Paket tidak menyertakan database.

Paket ini ditujukan untuk database baru. **Migrasi data dari database lama belum diverifikasi.** Jangan menimpa instalasi atau database lama; simpan cadangan dan uji pada salinan terlebih dahulu.

## Alur penggunaan singkat

1. Di admin, buat prodi. Opsional: jalankan `python manage.py muat_sdgs` untuk mengisi data SDGs awal.
2. Buat kurikulum, CPL, dan mata kuliah; gunakan template Excel yang tersedia untuk memasukkan mata kuliah dan matriks CPL jika diperlukan.
3. Buat periode melalui halaman kurikulum. Pada mata kuliah, buat atau salin RPS untuk periode yang diinginkan dan pastikan RPS yang benar dipilih.
4. Lengkapi deskripsi, CPMK, Sub-CPMK, komponen penilaian, dan pertemuan. RPS Word dan ekspor Eldiru/Moodle MBZ tersedia setelah syarat kelengkapan pada aplikasi terpenuhi.
5. Pada tab Nilai, buat kelas paralel, unduh template nilai untuk kelas tersebut, unggah nilai, periksa pratinjau, lalu simpan. Halaman Hasil menyediakan portofolio per kelas dan capaian.

Baca [panduan penggunaan AI](docs/PENGGUNAAN_AI.md) sebelum mengaktifkan bantuan AI atau mengirim data ke penyedia eksternal. Pengaturan nama universitas dan kop ujian tersedia di `config/settings.py`.

## Pengujian

```bash
python manage.py check
python manage.py test
```

Pada versi paket ini, pemeriksaan Django dan **165 pengujian otomatis** lulus pada lingkungan Python 3.12/Django 5.2. Pengujian mencakup alur salin RPS, nilai kelas paralel, portofolio, DOCX dan MBZ; tidak membuktikan semua situasi penggunaan maupun koneksi ke layanan AI nyata. Lakukan uji penerimaan dengan data contoh sebelum pemakaian.

## Sebelum memublikasikan

Jangan unggah database, data pribadi, API key, kunci enkripsi, `.env`, cadangan, atau virtual environment. Tinjau semua file dan riwayat Git sebelum publikasi. Aplikasi belum siap produksi: autentikasi dan otorisasi per mata kuliah, HTTPS, pengaturan rahasia, dan konfigurasi deployment perlu ditinjau.
