# Pembaruan bantuan AI untuk rincian RPS

Pembaruan ini dibuat berdasarkan versi SIKOBE yang sudah memuat Bantuan AI dan migrasi `0005_aiconfiguration`. Ini masih prototipe untuk uji terbatas, bukan sistem produksi siap pakai. Baca juga `PETUNJUK_BANTUAN_AI.md`: akun yang login belum dibatasi menurut kepemilikan mata kuliah, konfigurasi awal Django masih demo, dan enkripsi memerlukan kunci server yang disimpan secara aman. Penggunaan penyedia AI membutuhkan akses internet/API key, mungkin berbiaya, dan belum diuji dengan API nyata.

## Yang berubah
- AI penyusun rencana menghasilkan 4 CPMK bila terdapat 1–4 CPL; bila CPL lebih dari 4, jumlah CPMK sama dengan jumlah CPL. Tiap CPMK memiliki satu CPL dan satu Sub-CPMK; seluruh CPL harus terwakili. Validasi berlaku pada rencana AI, bukan perubahan data CPMK yang sudah ada.
- Karena rencana harus memetakan setiap Sub-CPMK ke satu atau lebih dari 16 pertemuan, lebih dari 16 CPL tidak dapat diproses oleh generator ini. Sistem memberi peringatan tanpa mengubah pemetaan kurikulum.
- Ada empat kolom baru per pertemuan: indikator, kriteria dan teknik, metode luring, aktivitas daring.
- Pada tab Pertemuan, tombol Bantuan AI mengirim nama MK, materi, deskripsi Sub-CPMK, rencana asesmen positif, dan asesmen bertanda kepada penyedia eksternal setelah persetujuan. Data mahasiswa tidak dimasukkan ke permintaan.
- Hanya pertemuan yang sudah mempunyai materi dan Sub-CPMK serta **semua empat rincian benar-benar kosong** yang diproses. Rincian yang sudah ada, termasuk berisi spasi, tidak ditimpa. Periksa dan sunting pratinjau sebelum klik Simpan. Bila materi/pemetaan/asesmen atau rincian berubah setelah draf dibuat, penyimpanan dibatalkan dan draf perlu dibuat lagi.
- Word RPS memakai rincian tersimpan tanpa memanggil AI. Untuk data lama yang kriteria/tekniknya kosong, teks teknik otomatis lama tetap dipakai.

## Cara memperbarui instalasi
1. Hentikan server dan cadangkan seluruh folder proyek, database, `media/`, konfigurasi, dan `obe/migrations/`. Uji pada salinan proyek dan database dahulu.
2. Ekstrak ZIP ke folder sementara. Jika Anda telah mengubah file lokal, bandingkan dan gabungkan secara manual; jangan asal menimpa.
3. Dari folder `sikobe`, salin/merge berkas berikut ke lokasi sama pada proyek lama:
   - `obe/models.py`, `obe/views.py`, `obe/urls.py`
   - `obe/ai_rps_views.py`
   - `obe/services/ai_provider.py`, `obe/services/ai_plan.py`, `obe/services/ai_rps.py`, `obe/services/rps.py`, `obe/services/rps_docx.py`
   - `obe/templates/obe/rps/pertemuan.html`, `obe/templates/obe/rps/ai_rps_preview.html`
   - `obe/migrations/0006_pertemuan_rps_fields.py`
   - Opsional untuk tes: file-file `obe/tests/test_ai_*.py`, `obe/tests/test_migrasi_pertemuan_rps.py`, `obe/tests/test_tampilan.py` dan `obe/tests/test_rps_docx.py` (gabungkan perubahan lokal).
4. Pertahankan database, `media/`, `config/settings.py`, file migrasi 0001–0005, dan kunci enkripsi AI server yang sudah ada. Jika Bantuan AI sebelumnya belum dipasang, ikuti `PETUNJUK_BANTUAN_AI.md` untuk dependensi dan kunci server sebelum melanjutkan.
5. Dari terminal pada folder salinan yang berisi `manage.py`:

```
conda activate obe
python -m pip install -r requirements.txt
python manage.py showmigrations obe
python manage.py migrate --plan
python manage.py migrate
python manage.py check
python manage.py test obe.tests.test_ai_plan obe.tests.test_ai_provider obe.tests.test_ai_views obe.tests.test_ai_rps obe.tests.test_rps_docx obe.tests.test_migrasi_pertemuan_rps obe.tests.test_tampilan.TestRpsPertemuanTambahan
python manage.py runserver
```

File `0006` sudah disediakan; jangan menjalankan `makemigrations` hanya untuk pembaruan ini. Jalankan perintah migrate hanya setelah mengecek rencananya dan mengamankan cadangan. Setelah uji salinan berhasil, ulangi pemasangan pada instalasi utama dengan cadangan baru.

## Batasan
AI belum diuji langsung terhadap layanan penyedia. Preview hanya tersedia sebelum penyimpanan; belum ada editor untuk mengubah keempat rincian setelah disimpan di UI. Jika rencana pembelajaran berubah sesudahnya, rincian tersimpan tidak otomatis diperbarui — periksa Word RPS dan data sebelum digunakan. Jangan mengedit data pertemuan yang sama secara bersamaan dari beberapa sesi, khususnya pada SQLite. Dua tes lama terkait fitur Pertemuan diketahui masih gagal; periksa penggunaan aplikasi secara menyeluruh.
