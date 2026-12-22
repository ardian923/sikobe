"""Test tampilan (butuh Django): tab Komponen Penilaian dan Pertemuan."""
from django.test import TestCase
from django.urls import reverse

from obe.models import Asesmen, Pertemuan, PertemuanAsesmen, SubCPMK
from obe.tests.test_hitung import Dasar


class TestPenilaian(Dasar):
    def setUp(self):
        super().setUp()
        self.mk, _ = self.buat_mk("MK", 3, [("CPL-01", 2), ("CPL-01", 2)])
        self.s1, self.s2 = SubCPMK.objects.filter(cpmk__rps__mata_kuliah=self.mk).order_by("kode")
        self.url = reverse("obe:rps_penilaian", args=[self.mk.pk])

    def test_halaman_tampil(self):
        self.assertEqual(self.client.get(self.url).status_code, 200)

    def test_simpan_valid(self):
        r = self.client.post(self.url, {f"p_{self.s1.pk}_proyek": "60", f"p_{self.s1.pk}_tugas": "40",
                                        f"p_{self.s2.pk}_tugas": "100"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(set(self.s1.asesmen.values_list("jenis", flat=True)), {"proyek", "tugas"})

    def test_total_salah_tidak_menyimpan(self):
        r = self.client.post(self.url, {f"p_{self.s1.pk}_proyek": "50", f"p_{self.s1.pk}_tugas": "40",
                                        f"p_{self.s2.pk}_tugas": "100"})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "harus 100")
        self.assertFalse(Asesmen.objects.filter(sub_cpmk=self.s1, jenis="proyek").exists())


class TestPertemuan(Dasar):
    def setUp(self):
        super().setUp()
        self.mk, _ = self.buat_mk("MK", 3, [("CPL-01", 2), ("CPL-01", 1)])
        self.s1, self.s2 = SubCPMK.objects.filter(cpmk__rps__mata_kuliah=self.mk).order_by("kode")
        self.p = Pertemuan.objects.create(rps=self.mk.rps.first(), nomor=99)

    def simpan(self, **data):
        return self.client.post(reverse("obe:pertemuan_simpan", args=[self.p.pk]), data)

    def test_petakan_dan_tandai(self):
        r = self.simpan(materi="Pengantar", sub=self.s1.pk)
        r = self.simpan(materi="Pengantar", sub=self.s1.pk, tanda=["tugas"])
        self.assertEqual(r.status_code, 200)
        self.p.refresh_from_db()
        self.assertEqual((self.p.materi, self.p.sub_cpmk_id), ("Pengantar", self.s1.pk))
        self.assertTrue(PertemuanAsesmen.objects.filter(pertemuan=self.p, asesmen__jenis="tugas").exists())

    def test_ganti_sub_menghapus_tanda(self):
        self.simpan(sub=self.s1.pk, tanda=["tugas"])
        self.simpan(sub=self.s2.pk, tanda=["tugas"])  # Sub-CPMK berubah: tanda direset
        self.assertFalse(PertemuanAsesmen.objects.filter(pertemuan=self.p).exists())

    def test_jenis_tak_ada_diabaikan(self):
        self.simpan(sub=self.s1.pk)
        self.simpan(sub=self.s1.pk, tanda=["uas"])  # UAS tidak ada di rencana Sub-CPMK ini
        self.assertFalse(PertemuanAsesmen.objects.filter(pertemuan=self.p).exists())

    def test_halaman_dan_atur_jumlah(self):
        url = reverse("obe:rps_pertemuan", args=[self.mk.pk])
        hal = self.client.get(url)
        self.assertEqual(hal.status_code, 200)
        self.assertContains(hal, "Acuan Sub-CPMK")
        self.assertContains(hal, "C1-S1")  # nama gabungan CPMK-Sub-CPMK
        self.client.post(reverse("obe:pertemuan_atur", args=[self.mk.pk]), {"jumlah": "3"})
        self.assertFalse(Pertemuan.objects.filter(rps=self.mk.rps.first(), nomor=99).exists())


class TestDeskripsiMK(Dasar):
    def test_simpan_deskripsi(self):
        mk, _ = self.buat_mk("MK", 3, [("CPL-01", 2)])
        url = reverse("obe:rps_cpl", args=[mk.pk])
        self.assertContains(self.client.get(url), "Deskripsi mata kuliah")
        self.assertEqual(self.client.post(url, {"deskripsi": "Mata kuliah ini membahas dasar pengolahan."}).status_code, 302)
        rps = mk.rps.first()
        rps.refresh_from_db()
        self.assertEqual(rps.deskripsi, "Mata kuliah ini membahas dasar pengolahan.")


class TestUnduhRPS(Dasar):
    def test_diblokir_bila_materi_belum_diisi(self):
        mk, _ = self.buat_mk("MK", 3, [("CPL-01", 2)])
        r = self.client.get(reverse("obe:rps_unduh", args=[mk.pk]))
        self.assertEqual(r.status_code, 302)  # kembali ke tab Pertemuan dengan pesan
        hal = self.client.get(reverse("obe:pertemuan_ringkasan", args=[mk.pk]))
        self.assertContains(hal, "Unduhan tersedia setelah semua pertemuan diisi")
        self.assertContains(hal, "Ekspor ke Eldiru (.mbz)")

    def test_unduh_bila_lengkap(self):
        from io import BytesIO

        from docx import Document
        mk, _ = self.buat_mk("MK", 3, [("CPL-01", 2)])
        Pertemuan.objects.filter(rps=mk.rps.first()).update(materi="Materi")
        r = self.client.get(reverse("obe:rps_unduh", args=[mk.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertIn("wordprocessingml", r["Content-Type"])
        doc = Document(BytesIO(r.content))
        self.assertIn("PROGRAM STUDI TEKNIK PERTANIAN", "\n".join(p.text for p in doc.paragraphs))
        hal = self.client.get(reverse("obe:pertemuan_ringkasan", args=[mk.pk]))
        self.assertContains(hal, "Unduh RPS (Word)")


class TestEksporEldiru(Dasar):
    def test_diblokir_lalu_berhasil(self):
        import tarfile
        from io import BytesIO
        mk, _ = self.buat_mk("MK", 3, [("CPL-01", 2)])
        url = reverse("obe:eldiru_unduh", args=[mk.pk])
        self.assertEqual(self.client.get(url).status_code, 302)   # materi belum diisi
        Pertemuan.objects.filter(rps=mk.rps.first()).update(materi="Materi")
        r = self.client.get(url)
        self.assertEqual(r.status_code, 200)
        self.assertIn(".mbz", r["Content-Disposition"])
        nama = tarfile.open(fileobj=BytesIO(r.content), mode="r:gz").getnames()
        self.assertIn("moodle_backup.xml", nama)
        hal = self.client.get(reverse("obe:pertemuan_ringkasan", args=[mk.pk]))
        self.assertContains(hal, 'href="%s?rps=%s"' % (url, mk.rps.first().pk))


class TestAngkatan(Dasar):
    def test_atribut_dan_penyaring(self):
        from obe.models import Mahasiswa
        for nim in ("A1C024010", "A1C024011", "A1C023001"):
            Mahasiswa.objects.create(nim=nim, nama=nim, prodi=self.prodi)
        self.assertEqual(Mahasiswa.objects.get(nim="A1C024010").tahun_angkatan, 2024)
        self.assertEqual(sorted(m.nim for m in Mahasiswa.objects.angkatan(2024)), ["A1C024010", "A1C024011"])
        self.assertEqual(Mahasiswa.objects.angkatan(2023).count(), 1)


class TestSDGs(Dasar):
    def setUp(self):
        super().setUp()
        from obe.models import SDGs
        self.s2 = SDGs.objects.create(kode="SDGs 02", deskripsi="Mengakhiri kelaparan")
        self.s13 = SDGs.objects.create(kode="SDGs 13", deskripsi="Mengatasi perubahan iklim")

    def test_form_cpl_dengan_dan_tanpa_sdgs(self):
        from obe.models import CPL
        url = reverse("obe:cpl_tambah", args=[self.kur.pk])
        self.assertContains(self.client.post(url, {"kode": "CPL-05", "deskripsi": "x", "sdgs": self.s2.pk}), "form-area")
        self.assertEqual(CPL.objects.get(kurikulum=self.kur, kode="CPL-05").sdgs, self.s2)
        self.client.post(url, {"kode": "CPL-06", "deskripsi": "y"})   # tanpa SDGs: boleh
        self.assertIsNone(CPL.objects.get(kurikulum=self.kur, kode="CPL-06").sdgs)
        # formulir ubah menampilkan dropdown SDGs
        ubah = self.client.get(reverse("obe:cpl_ubah", args=[CPL.objects.get(kode="CPL-05").pk]))
        self.assertContains(ubah, "SDGs 02")
        self.assertContains(ubah, "tidak dipetakan")

    def test_kolom_sdgs_di_tabel_kurikulum(self):
        self.cpl["CPL-01"].sdgs = self.s2
        self.cpl["CPL-01"].save()
        hal = self.client.get(reverse("obe:kurikulum", args=[self.kur.pk]))
        self.assertContains(hal, "<th>SDGs</th>")
        self.assertContains(hal, "SDGs 02")

    def test_data_rps_sdgs_unik_dari_cpl_yang_didukung(self):
        from obe.services import rps
        self.cpl["CPL-01"].sdgs = self.s2
        self.cpl["CPL-01"].save()
        self.cpl["CPL-02"].sdgs = self.s2          # SDGs yang sama: ditulis sekali
        self.cpl["CPL-02"].save()
        mk, _ = self.buat_mk("MK", 3, [("CPL-01", 2), ("CPL-02", 2)])
        self.assertEqual(rps.data_rps(mk)["sdgs"], [(2, "Mengakhiri kelaparan")])
        mk2, _ = self.buat_mk("MK2", 3, [("CPL-01", 2)])
        self.cpl["CPL-01"].sdgs = None
        self.cpl["CPL-01"].save()
        self.assertEqual(rps.data_rps(mk2)["sdgs"], [])   # tanpa pemetaan: bagian dihilangkan

    def test_perintah_muat_sdgs(self):
        from django.core.management import call_command

        from obe.models import SDGs
        self.s2.deskripsi = "Diubah admin"
        self.s2.save()
        call_command("muat_sdgs")
        self.assertEqual(SDGs.objects.count(), 16)                       # SDGs 02 dan 13 sudah ada, 14 ditambahkan
        self.assertEqual(SDGs.objects.get(kode="SDGs 02").deskripsi, "Diubah admin")  # tidak ditimpa
        call_command("muat_sdgs")
        self.assertEqual(SDGs.objects.count(), 16)                       # idempoten


class TestUrutanTab(Dasar):
    def test_soal_ujian_tepat_setelah_pertemuan(self):
        mk, _ = self.buat_mk("MK", 3, [("CPL-01", 2)])
        html = self.client.get(reverse("obe:rps_pertemuan", args=[mk.pk])).content.decode()
        urutan = [html.index(t) for t in ('>Pertemuan</a>', '>Soal Ujian</a>', '>Nilai</a>', '>Hasil</a>')]
        self.assertEqual(urutan, sorted(urutan))

class TestRpsPertemuanTambahan(Dasar):
    def test_data_dan_word_serta_fallback_teknik_lama(self):
        from io import BytesIO
        from docx import Document
        from obe.services import rps, rps_docx

        mk, _ = self.buat_mk("RPS", 3, [("CPL-01", 1)])
        p = mk.rps.first().pertemuan.first()
        self.assertEqual((p.indikator, p.kriteria_teknik, p.metode_luring, p.aktivitas_daring), ("", "", "", ""))
        asesmen = p.sub_cpmk.asesmen.first()
        PertemuanAsesmen.objects.create(pertemuan=p, asesmen=asesmen)
        p.materi = "Materi lama"
        p.save()
        lama = rps.data_rps(mk)["mingguan"][0]
        self.assertEqual(lama["teknik"], rps_docx.teknik_penilaian([asesmen.jenis], p.materi))
        p.indikator = "Indikator unik"
        p.kriteria_teknik = "Kriteria dan teknik unik"
        p.metode_luring = "Luring unik"
        p.aktivitas_daring = "Daring unik"
        p.save()
        data = rps.data_rps(mk)
        baris = data["mingguan"][0]
        self.assertEqual([baris[k] for k in ("indikator", "teknik", "metode_luring", "aktivitas_daring")],
                         [p.indikator, p.kriteria_teknik, p.metode_luring, p.aktivitas_daring])
        doc = Document(BytesIO(rps_docx.buat_rps(data)))
        cells = doc.tables[-1].rows[2].cells
        self.assertEqual([cells[i].text for i in (2, 3, 4, 5, 6)],
                         [p.indikator, p.kriteria_teknik, p.metode_luring, p.aktivitas_daring, p.materi])
