# Pembaruan SIKOBE: Portofolio

1. Hentikan server Django dengan Ctrl+C. Salin seluruh folder proyek lama sebagai cadangan, terutama `db.sqlite3`, folder `media/`, `config/settings.py`, dan `obe/migrations/`.
2. Ekstrak ZIP ini ke folder sementara. Dari folder hasil ekstrak, salin dan timpa hanya file berikut ke folder proyek lama dengan struktur yang sama:
   - `obe/views.py`
   - `obe/urls.py`
   - `obe/templates/obe/rps/hasil.html`
   - `obe/services/portofolio.py`
   - `obe/services/portofolio_template.docx`
   - `obe/tests/test_portofolio.py` (opsional untuk pengujian)
3. Jangan menimpa `db.sqlite3`, `media/`, `config/settings.py`, atau `obe/migrations/`. Jika file yang ditimpa sudah Anda modifikasi, gabungkan perubahan secara manual agar penyesuaian lama tidak hilang. Pembaruan ini berdasarkan ZIP awal yang dikirim.
4. Buka terminal di folder proyek lama yang berisi `manage.py`, aktifkan environment Python yang biasa dipakai. Contoh jika memakai conda:

```
conda activate obe
python -m pip install "matplotlib>=3.8" "python-docx>=1.1"
python manage.py check
python manage.py test obe.tests.test_portofolio
python manage.py runserver
```

Tidak ada perubahan model atau kebutuhan migrasi baru. Jangan jalankan `makemigrations` khusus untuk pembaruan ini.

## Penggunaan dan batasan
Buka mata kuliah → Hasil → pilih kelas → **Unduh Portofolio**. Perhitungan memerlukan pertemuan yang telah dipetakan. Fakultas dan dosen tetap berupa isian templat. Untuk portofolio, ambang individu CPL, CPMK dan Sub-CPMK adalah 56 dan target ketuntasan kelas CPMK adalah 75%. Target kelas CPL dan Sub-CPMK belum ditetapkan. Interpretasi dan kesimpulan masih berupa kerangka templat. Skor asesmen yang belum ada dihitung sebagai 0 sesuai aplikasi lama.

Nilai huruf dan kelulusan memakai nilai akhir setelah pembulatan dua desimal (ROUND_HALF_UP); 46,00 ke atas lulus. DE tidak digunakan. Grafik yang dapat dihitung berasal dari kelas yang dipilih. Periksa hasil Word: posisi halaman dan lebar tabel dapat berubah bergantung pada data dan aplikasi pembuka.

## Pembaruan aturan portofolio terbaru
Untuk portofolio, ambang individu CPL, CPMK dan Sub-CPMK ditetapkan 56; target ketuntasan kelas CPMK 75%. Target kelas CPL dan Sub-CPMK belum ditetapkan. Nilai CPMK adalah rata-rata Sub-CPMK berbobot jumlah pertemuan. Jika suatu CPMK tidak memiliki pertemuan, nilainya tidak dapat dihitung dan tidak dimasukkan ke perhitungan ketuntasan.

Untuk memasang dependensi, salin juga `requirements.txt` dari ZIP ke proyek lama (gabungkan dulu jika Anda telah menambahkan dependensi sendiri), lalu jalankan:

```
conda activate obe
python -m pip install -r requirements.txt
python manage.py runserver
```

Rekapitulasi tidak mencantumkan nama mahasiswa dan dibuat pada halaman landscape; bagian analisis berikutnya kembali ke portrait. Grafik dengan sumbu diberi label.

## Fitur Soal Ujian
Pembaruan ini juga menambahkan tab Soal Ujian. Salin berkas tambahan berikut dari ZIP ke proyek lama, selain daftar awal di atas:
- `obe/services/soal_ujian.py`
- `obe/templates/obe/rps/soal.html`
- `obe/tests/test_soal_ujian.py` dan `obe/tests/test_tampilan.py` (opsional untuk pengujian; gabungkan perubahan lokal lebih dahulu).

`obe/views.py` dan `obe/urls.py` pada ZIP sudah mencakup fitur ini dan portofolio. Pilih UTS/UAS, isi periode dan jumlah soal per Sub-CPMK, klik Perbarui pratinjau lalu Unduh .docx. Lembar soal berupa kerangka kosong untuk diisi dosen; bukan pembuat soal otomatis. Persentase diambil dari matriks asesmen, sedangkan bobot nilai MK dihitung berdasarkan pemetaan pertemuan. Pemetaan pertemuan diperlukan sebelum unduhan. Tidak ada perubahan database/migrasi.

## Perubahan format soal
Tabel soal memuat Sub-CPMK, CPL, dan kemampuan yang diujikan tanpa kolom bobot. Setiap Sub-CPMK memiliki kelompok soal tersendiri; jumlah soal berlaku untuk masing-masing Sub-CPMK dan nomor dimulai lagi dari 1. Tidak ada kolom skor.
