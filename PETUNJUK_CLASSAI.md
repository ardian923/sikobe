# Menggunakan Classai Router di SIKOBE

1. Instal dependensi dan jalankan migrasi sesuai README dan PETUNJUK_AI.md. Atur OBE_AI_ENCRYPTION_KEY yang stabil dan rahasia pada server.
2. Siapkan API key Classai Router melalui https://router.classai.id/dashboard/api-keys dan pastikan akun memiliki akses dan saldo/paket yang diperlukan.
3. Login ke SIKOBE dan buka /pengaturan/ai/. Pilih **Classai Router**, pilih model, masukkan API key Classai, dan simpan. Jangan memasukkan API key ke kode atau membagikannya.
4. Gunakan tombol bantuan AI pada mata kuliah/RPS seperti biasa. Tinjau hasil sebelum menyimpannya. Data mata kuliah dan CPL atau rincian pertemuan yang relevan akan dikirim ke Classai setelah persetujuan pengguna.

Model tersedia dalam daftar aplikasi: deepseek-v4.1-flash, glm-5.3-flash, minimax-m2.7, qwen3.7-plus, claude-sonnet-5.5, claude-sonnet-5, dan claude-sonnet-4.6. Ketersediaan, biaya, dan dukungan format JSON dapat berbeda menurut model dan berubah di Classai. Lihat https://router.classai.id/docs dan https://router.classai.id/model. Rencana dan rincian RPS membutuhkan respons JSON yang sesuai validasi aplikasi; jika gagal coba model lain. Kode menggunakan https://router.classai.id/v1/chat/completions.

Panggilan AI memerlukan koneksi internet dan dapat memakai kredit. Pengujian otomatis menggunakan respons tiruan, bukan API sungguhan.
