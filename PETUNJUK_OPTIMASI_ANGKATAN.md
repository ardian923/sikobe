# Pembaruan performa capaian angkatan

Pembaruan ini berdasarkan ZIP SIKOBE yang sudah memuat diagnosis CPL dan migrasi `0004_cpmk_cpl`. Perubahan hanya pada:

- `obe/services/hitung.py`: ringkasan per angkatan menggunakan pembacaan database berkelompok; rumus tetap.
- `obe/templates/obe/capaian/mahasiswa.html`: tulisan `(belum terdaftar)` memakai warna peringatan.
- Tes opsional: `obe/tests/test_capaian_kelompok_batch.py` dan `obe/tests/test_warna_capaian.py`.

## Pemasangan

1. Hentikan server dengan Ctrl+C. Cadangkan folder proyek, termasuk database, `media/`, `config/settings.py`, migrasi, serta file yang akan ditimpa.
2. Ekstrak ZIP ke folder sementara, jangan langsung menimpa database.
3. Pastikan instalasi Anda sudah memakai pembaruan diagnosis CPL sebelumnya. Bandingkan file lokal dengan ZIP; jika Anda telah melakukan perubahan sendiri, gabungkan secara manual.
4. Salin dua file utama di atas ke folder dan lokasi yang sama dalam proyek lama; tes dapat disalin juga jika ingin menjalankannya. Jangan menimpa database, folder media, konfigurasi, atau migrasi.
5. Dari terminal pada folder proyek, jalankan:

```bash
conda activate obe
python -m pip install -r requirements.txt
python manage.py check
python manage.py test obe.tests.test_capaian_kelompok_batch obe.tests.test_warna_capaian
python manage.py runserver
```

Tidak ada perubahan model atau database dalam pembaruan optimasi ini; tidak perlu menjalankan `makemigrations` atau migrasi baru jika migrasi pembaruan sebelumnya sudah diterapkan.

Buka Capaian CPL → Per angkatan dan bandingkan nilai serta waktu buka. Pada halaman Per mahasiswa, MK wajib yang belum terdaftar diberi teks kuning. Hasil pengukuran fungsi pada salinan data dummy dengan 130 mahasiswa dan 11 CPL: sekitar 33 detik dan lebih dari 9.000 query tercatat sebelum optimasi, dibanding sekitar 0,19 detik dan 7 query sesudahnya. Ini bukan pengukuran waktu keseluruhan halaman atau jaminan performa pada perangkat lain.
