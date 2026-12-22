# Penggunaan bantuan AI

> Fitur ini masih untuk uji coba. Pengujian otomatis menggunakan respons tiruan, bukan koneksi ke API penyedia yang nyata. Tombol pembuat rencana AI pada halaman CPMK tersedia untuk RPS yang memenuhi syarat; perpindahan periode saat pratinjau memiliki pengujian otomatis dasar. Jangan menganggap seluruh alur AI siap digunakan.

## Persiapan server

1. Pasang dependensi dan jalankan migrasi seperti dijelaskan di [README](../README.md).
2. Buat kunci enkripsi Fernet **sekali saja** di lingkungan aman:

   ```bash
   python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
   ```

3. Simpan hasilnya secara rahasia dan berikan sebagai environment variable `OBE_AI_ENCRYPTION_KEY` pada proses aplikasi dan semua worker. Gunakan kunci stabil yang sama di semua instance; jangan menaruhnya di kode, repositori, log, atau membagikannya.
4. Cadangkan kunci secara aman dan terpisah dari database. Jika kunci hilang atau diganti, API key yang telah disimpan tidak dapat dibaca; rotasi otomatis tidak tersedia.
5. Masuk ke aplikasi dan buka `/pengaturan/ai/`. Pilih penyedia dan model yang ditawarkan aplikasi, masukkan API key, lalu simpan. API key kosong ketika mengubah pengaturan mempertahankan kunci sebelumnya; saat mengganti penyedia, masukkan kunci baru.

## Penggunaan dan keterbatasan

Aplikasi memiliki jalur bantuan deskripsi, penyusunan rencana, dan rincian pertemuan. Pilih mata kuliah dan RPS/periode yang benar, baca persetujuan pengiriman data, dan periksa hasil atau pratinjau sebelum menyimpan. Pastikan periode yang ditampilkan pada pratinjau sesuai sebelum menyimpan.

Data mata kuliah, CPL, deskripsi, atau rincian pertemuan yang relevan dikirim ke penyedia yang dipilih setelah persetujuan. Nama, NIM, dan nilai mahasiswa tidak dimaksudkan masuk ke permintaan AI. Periksa kebijakan penyedia dan jangan kirim data sensitif tanpa dasar yang sesuai. Respons AI dapat keliru: dosen tetap bertanggung jawab meninjau hasil.

Fitur rincian pertemuan menargetkan pertemuan yang memiliki materi dan Sub-CPMK serta empat rincian yang kosong; rincian yang sudah ada tidak ditimpa. Perubahan data setelah draf dibuat dapat membatalkan penyimpanan dan mengharuskan pembuatan draf ulang. Word RPS memakai data tersimpan, bukan memanggil AI saat diekspor.

Daftar penyedia dan model di aplikasi adalah konfigurasi contoh; akses model, ketersediaan, format respons, biaya, dan paket API dapat berubah. Pemakaian nyata membutuhkan akses internet, akun API, dan mungkin biaya; langganan aplikasi chat belum tentu mencakup API. Pilihan Classai Router dijelaskan di [panduan Classai](CLASSAI.md).

## Keamanan

Konfigurasi bawaan bersifat demo, dan akun yang dapat masuk belum dibatasi menurut kepemilikan mata kuliah. Sebelum penggunaan nyata, tinjau autentikasi dan otorisasi per mata kuliah, HTTPS, pengelolaan rahasia, database/cadangan, serta nonaktifkan DEBUG. Jangan memasukkan API key ke percakapan atau membagikannya.
