# Pembaruan cakupan SKS pendukung

Pembaruan ini dibuat untuk versi SIKOBE yang sudah menggunakan diagnosis CPL dan optimasi angkatan sebelumnya. Hentikan server dan cadangkan proyek, database, konfigurasi, media, dan file yang akan diganti. Ekstrak ZIP ke folder sementara. Bandingkan dan gabungkan perubahan lokal sebelum menimpa file.

Salin ke lokasi yang sama dalam proyek lama:
- `obe/services/hitung.py`
- `obe/templates/obe/capaian/mahasiswa.html`
- `obe/templates/obe/capaian/diagnosis.html`
- Opsional untuk tes: `obe/tests/test_cakupan_wajib.py`, `obe/tests/test_warna_capaian.py` dan `obe/tests/test_capaian_kelompok_batch.py`.

Dari folder proyek:
```
conda activate obe
python manage.py check
python manage.py test obe.tests.test_cakupan_wajib obe.tests.test_warna_capaian obe.tests.test_capaian_kelompok_batch
python manage.py runserver
```
Tidak ada perubahan model atau migrasi untuk pembaruan ini. Buka Capaian CPL → Per mahasiswa. Cakupan dihitung dari SKS MK wajib yang terdaftar dibagi total SKS wajib pendukung. Tanda * pada cakupan berarti ada MK pilihan pendukung yang tidak masuk persentase. –* berarti hanya ada MK pilihan. Jika tidak ada MK pendukung, ditampilkan – tanpa bintang. Status dan nilai CPL tetap memakai aturan yang telah disepakati. Pada halaman diagnosis, MK yang belum terdaftar ditandai kuning di sebelah nama.
