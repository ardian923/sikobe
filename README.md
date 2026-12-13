# SIKOBE (demo) — tahap 1 sampai 9

Django + HTMX + Tailwind/DaisyUI (CDN). Basis data SQLite.

## Menjalankan
```bash
conda create -n obe python=3.12 -y && conda activate obe
pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```
Untuk basis data lama yang dibuat sebelum proyek memiliki berkas migrasi: cadangkan basis data terlebih dahulu. Pastikan seluruh tabel `obe_*` sesuai skema lama 0001 (termasuk semua kolom dan constraint); `--fake-initial` hanya memeriksa keberadaan tabel, bukan kesesuaian skema. Jalankan `python manage.py migrate --fake-initial` hanya setelah memverifikasi skema tersebut. Basis data kosong cukup menggunakan `migrate` biasa. Migrasi 0002 hanya mengisi CPL CPMK bila semua Sub-CPMK menunjuk satu CPL yang ada dalam rencana MK; kasus lain dibiarkan kosong dan perlu diperiksa di tab CPMK. Data Sub-CPMK lama tidak diubah. Memilih dan menyimpan CPL CPMK akan menyelaraskan seluruh Sub-CPMK dan dapat mengubah hasil CPL; tinjau konflik terlebih dahulu.

1. Buka http://127.0.0.1:8000/admin/ dan buat satu **Prodi** (kode, nama). Opsional: `python manage.py muat_sdgs` memuat 16 SDGs awal (admin dapat menambah atau mengubahnya di halaman admin, tabel SDGs).
2. Buka http://127.0.0.1:8000/ , buat **kurikulum** (ID = tahun mulai), tambah **CPL** (pemetaan SDGs bersifat opsional).
3. Unduh template Excel di halaman kurikulum, isi mata kuliah dan matriks CPL, unggah.
4. Daftar mata kuliah, tombol **RPS**: tab CPL MK, CPMK, Sub-CPMK, Komponen Penilaian, Pertemuan.
5. Urutan yang disarankan: CPMK, Sub-CPMK, Komponen Penilaian (matriks persentase), lalu Pertemuan (bobot dan normalisasi terhitung setelah ada pertemuan).
6. Tab **Nilai**: buat kelas (periode, mis. 20232), unduh template Excel, isi, unggah, periksa pratinjau, lalu simpan. Tabel nilai per asesmen dan per Sub-CPMK muncul di halaman kelas.

7. Tab **Pertemuan**: setelah semua pertemuan punya Sub-CPMK dan materi, tombol **Unduh RPS (Word)** aktif (landscape A4). Ubah nama universitas di `config/settings.py` (`NAMA_UNIVERSITAS`).

8. Tombol **Ekspor ke Eldiru (.mbz)** (syarat sama dengan RPS): menghasilkan berkas cadangan Moodle 4.5 berisi General (deskripsi, capaian pembelajaran, RPS kosong, kontak dosen), topik mingguan per pertemuan (jurnal perkuliahan, pokok bahasan), dan kop soal untuk UTS/UAS. Ubah kop di `KOP_UJIAN` pada `config/settings.py`. Impor lewat Eldiru: Restore, unggah .mbz.

9. Tab **Hasil** pada RPS: capaian satu kelas (rata-rata, terendah, median, tertinggi, persen tercapai per CPL dan Sub-CPMK). Tombol **Capaian CPL** di halaman kurikulum: per mahasiswa (grafik per semester), per kelas, dan per angkatan (tahun angkatan dari NIM). Ambang diambil dari prodi (bawaan 56).

## Tes
```bash
python -m unittest obe.tests.test_bobot obe.tests.test_excel obe.tests.test_matriks obe.tests.test_excel_nilai obe.tests.test_rps_docx obe.tests.test_mbz obe.tests.test_angkatan obe.tests.test_sdgs obe.tests.test_grafik   # tanpa Django
python manage.py test obe                                       # termasuk tes ORM
```
