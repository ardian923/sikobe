# Petunjuk pembaruan CPL dan diagnosis

Pembaruan ini ditujukan untuk proyek dengan riwayat migrasi `obe.0001_initial`, `obe.0002_matakuliah_deskripsi`, dan `obe.0003_sdgs_cpl_sdgs`, sesuai folder migrasi dan database dummy yang diberikan. Jika nama/isi migrasi atau kode lokal berbeda, jangan menimpa secara langsung: lakukan penggabungan dan konsultasikan terlebih dahulu.

## 1. Cadangkan sebelum memperbarui

1. Hentikan server Django dengan Ctrl+C dan hentikan proses lain yang sedang menulis database.
2. Buat salinan lengkap seluruh folder proyek di lokasi lain, termasuk `db.sqlite3`, `media/`, `config/settings.py`, dan folder `obe/migrations/`. Pastikan salinan bisa dibaca. Jangan menimpa cadangan.
3. Ekstrak ZIP pembaruan ke folder sementara, bukan langsung menimpa proyek lama.

## 2. Perbarui file

Salin file berikut dari folder `sikobe` di hasil ekstraksi ke lokasi yang sama pada proyek lama. Jika ada perubahan lokal pada file-file tersebut, gabungkan secara manual; menimpa file berarti mengganti penyesuaian Anda.

- `obe/models.py`, `obe/forms.py`, `obe/views.py`, `obe/urls.py`
- `obe/services/hitung.py`
- `obe/templates/obe/rps/_cpmk_tabel.html`
- `obe/templates/obe/capaian/mahasiswa.html`, `obe/templates/obe/capaian/angkatan.html`, `obe/templates/obe/capaian/diagnosis.html`
- `obe/migrations/0004_cpmk_cpl.py`
- Opsional untuk pengujian: `obe/tests/test_hitung.py`, `obe/tests/test_hasil.py`, `obe/tests/test_pemetaan_cpmk.py`

Pertahankan migrasi `0001`, `0002_matakuliah_deskripsi`, dan `0003_sdgs_cpl_sdgs` milik instalasi lama; ZIP juga menyertakan salinan file migrasi tersebut. Jangan menyalin file database dari luar ke instalasi lama dan jangan menimpa `config/settings.py` atau `media/`.

Jika Anda belum memasang pembaruan Soal Ujian dan portofolio sebelumnya, daftar file di atas tidak cukup untuk menambahkan kedua fitur itu: gabungkan juga file fitur terkait dari proyek ZIP secara hati-hati. `views.py` yang disertakan merujuk pada layanan tersebut. Jangan menimpa perubahan lokal tanpa membandingkannya.

## 3. Uji dahulu pada salinan proyek dan database

Buka terminal pada folder **salinan untuk uji**, aktifkan environment, lalu:

```bash
conda activate obe
python -m pip install -r requirements.txt
python manage.py showmigrations obe
python manage.py migrate --plan
python manage.py migrate
python manage.py check
python manage.py test obe.tests.test_hitung obe.tests.test_hasil obe.tests.test_pemetaan_cpmk
python manage.py runserver
```

Periksa rencana migrasi sebelum menjalankannya. Migrasi `0004_cpmk_cpl` mengisi CPL CPMK hanya bila semua Sub-CPMK induknya memiliki satu CPL yang sama dan CPL tersebut ada dalam rencana MK. CPMK tanpa Sub-CPMK atau dengan data konflik tetap kosong; di tab CPMK pilih CPL secara manual setelah memeriksa dampaknya. Pengubahan CPL akan menyelaraskan seluruh Sub-CPMK pada CPMK tersebut dan dapat mengubah perhitungan capaian.

Setelah berhasil di salinan, lakukan langkah yang sama pada instalasi yang hendak diperbarui, **setelah membuat cadangan baru**. Tidak perlu menjalankan `makemigrations` untuk pembaruan yang disediakan.

## 4. Periksa hasil

- Buka tab CPMK mata kuliah, pastikan CPL setiap CPMK benar dan tangani tanda **Perlu memilih CPL**.
- Buka Kurikulum → Capaian CPL → Per mahasiswa → pilih mahasiswa → **Lihat diagnosis**.
- Periksa MK wajib yang terdaftar, MK pilihan, nilai berbobot SKS, status, dan penanda nilai belum lengkap. Buka rincian MK untuk melihat CPMK, Sub-CPMK, dan asesmen.
- Skor kosong dihitung sebagai 0 tetapi ditandai berbeda dari skor 0 yang tersimpan. Nilai dan status dapat berubah setelah skor atau MK pilihan bertambah.
- Untuk CPL yang hanya didukung MK pilihan, status akhir membutuhkan lebih dari 3 SKS pendukung yang terdaftar. Nilai minimal 56 mencapai ambang bawaan; ambang aktual mengikuti pengaturan prodi.

## Hasil pengujian dan keterbatasan

Migrasi ini diuji pada salinan database dummy yang Anda kirim: 4 dari 4 CPMK terpetakan, tanpa konflik dan pemeriksaan integritas SQLite berhasil. Ini bukan jaminan bahwa database lain memiliki isi atau struktur yang sama.

Dua tes lama terkait penyimpanan tanda asesmen dan pengaturan jumlah pertemuan diketahui masih gagal. Jangan menganggap seluruh aplikasi bebas kesalahan. Login, otorisasi, penempatan server dan keamanan produksi perlu ditinjau sebelum menggunakan data nyata.
