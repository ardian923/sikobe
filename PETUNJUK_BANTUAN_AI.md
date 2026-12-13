# Petunjuk fitur Bantuan AI — versi uji

## Keamanan dan cakupan
Fitur AI ini prototipe untuk uji terbatas, **bukan konfigurasi produksi siap pakai**. Aplikasi asal masih memiliki DEBUG aktif, kunci rahasia contoh, serta belum membatasi kepemilikan mata kuliah per dosen. Akun yang dapat masuk dapat meminta atau menyimpan rencana pada mata kuliah mana pun. Jangan gunakan data sensitif/nyata sebelum autentikasi, otorisasi per mata kuliah, HTTPS, pengelolaan rahasia, dan konfigurasi produksi ditinjau.

Pilihan model disediakan sebagai contoh dan bisa tidak tersedia pada akun atau telah dihentikan oleh penyedia. Belum ada uji langsung dengan API key/akun penyedia; tes koneksi menggunakan respons tiruan. Pemakaian nyata memerlukan akun API, koneksi internet, model yang tersedia dan dapat menimbulkan biaya. Tidak semua langganan chat mencakup API.

Prompt dan data MK/CPL dikirim ke penyedia yang dipilih setelah persetujuan. Bantuan deskripsi hanya mengirim nama MK dan CPL; bantuan rencana mengirim nama MK, SKS, deskripsi tersimpan dan CPL. Nama/NIM/nilai mahasiswa tidak dimasukkan. Evaluasi hasil AI harus dilakukan dosen.

## Pembaruan instalasi lama
1. Hentikan server. Cadangkan seluruh folder proyek dan database, media, konfigurasi dan migrasi. Ekstrak ZIP ke folder sementara. Uji pada salinan sebelum instalasi utama.
2. Bandingkan perubahan lokal. Dari folder `sikobe`, salin/merge: `requirements.txt`, `obe/models.py`, `obe/admin.py`, `obe/views.py`, `obe/urls.py`, `obe/ai_config_crypto.py`, `obe/ai_config_forms.py`, `obe/ai_config_views.py`, `obe/ai_views.py`, `obe/services/ai_provider.py`, `obe/services/ai_plan.py`, `obe/migrations/0005_aiconfiguration.py`, `obe/templates/obe/base.html`, `obe/templates/obe/ai_settings.html`, `obe/templates/obe/rps/cpl.html`, `obe/templates/obe/rps/cpmk.html`, `obe/templates/obe/rps/ai_preview.html`. Tes `obe/tests/test_ai_*.py` dapat disalin. Pertahankan migrasi lama 0001–0004, database dan media Anda. File ini mengasumsikan pembaruan CPL sebelumnya sudah dipasang.
3. Instal dependensi dan siapkan kunci enkripsi server. Kunci hanya dibuat **sekali**, disimpan di tempat rahasia yang aman dan dicadangkan secara terpisah dari database; semua instance aplikasi harus menggunakan kunci yang sama. Jika hilang/berubah, API key tersimpan tidak bisa dibaca. Jangan masukkan kunci atau API key ke ZIP, repositori, log, atau percakapan.

```bash
conda activate obe
python -m pip install -r requirements.txt
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Salin keluaran secara aman, lalu set untuk sesi server (jangan simpan pada shell history yang dapat dibaca orang lain):

```bash
export OBE_AI_ENCRYPTION_KEY='ISI_KUNCI_ENKRIPSI_SERVER'
python manage.py showmigrations obe
python manage.py migrate --plan
python manage.py migrate
python manage.py check
python manage.py runserver
```

Kunci environment tidak otomatis bertahan jika terminal ditutup. Konfigurasi tetap yang aman bergantung pada sistem deployment. Jangan gunakan `makemigrations`: file `0005_aiconfiguration` sudah disediakan.

4. Login sebagai dosen, buka Pengaturan AI, pilih penyedia, model dan isi API key. API key terenkripsi dan tidak ditampilkan lagi. Pada CPL MK gunakan Bantuan AI untuk mengisi kotak deskripsi dan simpan secara manual. Pada CPMK gunakan Bantuan AI hanya jika rencana kosong, periksa/edit CPMK, Sub-CPMK, persentase dan 16 pertemuan, lalu simpan hasil. Validasi ulang dilakukan di server.

## Batasan pratinjau dan konkurensi
Pratinjau mendukung pengeditan nilai bidang yang dihasilkan, tetapi belum menyediakan tombol menambah/menghapus CPMK atau Sub-CPMK. Gunakan JavaScript. Tanda asesmen pertemuan diedit sebagai daftar jenis dipisahkan koma. Jika kode CPMK/Sub-CPMK diubah, rujukan pada pertemuan harus disesuaikan.

Pengecekan rencana kosong diulang sebelum menyimpan dalam transaksi. SQLite tidak mendukung penguncian baris `select_for_update` dan jalur edit lain belum memakai kunci bersama: **jangan mengedit rencana yang sama dari beberapa sesi secara bersamaan**. Sesi/draf berisi teks rencana dan bersifat sementara; gunakan session backend database bawaan, jangan gunakan signed-cookie sessions untuk menyimpan draf.

## Pengujian
```
python manage.py test obe.tests.test_ai_configuration obe.tests.test_ai_provider obe.tests.test_ai_plan obe.tests.test_ai_views
```
Dua tes lama fitur Pertemuan masih gagal pada tes keseluruhan. Periksa halaman, perhitungan, serta hasil dokumen pada salinan data sebelum dipakai.
