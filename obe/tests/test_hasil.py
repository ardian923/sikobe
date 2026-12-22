"""Test halaman Hasil dan Capaian CPL (butuh Django)."""
from django.urls import reverse

from obe.models import Mahasiswa
from obe.tests.test_hitung import Dasar


class TestHasil(Dasar):
    def mhs_baru(self, nim, nama="X"):
        return Mahasiswa.objects.create(nim=nim, nama=nama, prodi=self.prodi)

    def test_hasil_kelas(self):
        mk, a = self.buat_mk("A", 3, [("CPL-01", 3), ("CPL-01", 3)])
        kelas, _ = self.ikut(mk, "20231", a, [80, 60], mahasiswa=self.mhs_baru("A1C024010"))   # nilai CPL 70
        self.ikut_lagi(kelas, a, [40, 40], self.mhs_baru("A1C024011"))                          # nilai CPL 40
        r = self.client.get(reverse("obe:rps_hasil", args=[mk.pk]) + f"?rps={kelas.rps_id}&kelas={kelas.pk}")
        self.assertContains(r, "CPL-01")
        self.assertContains(r, "C1-S1")          # baris Sub-CPMK
        self.assertContains(r, "1 dari 2")       # ambang 56: hanya yang bernilai 70
        self.assertContains(r, "55,00")          # rata-rata CPL (70 dan 40)

    def test_hasil_tanpa_pertemuan(self):
        mk, a = self.buat_mk("A", 3, [("CPL-01", 0)])
        kelas, _ = self.ikut(mk, "20231", a, [80])
        r = self.client.get(reverse("obe:rps_hasil", args=[mk.pk]), {"rps": kelas.rps_id})
        self.assertContains(r, "Isi tab Pertemuan dulu")

    def test_hasil_tanpa_kelas(self):
        mk, _ = self.buat_mk("A", 3, [("CPL-01", 2)])
        self.assertContains(self.client.get(reverse("obe:rps_hasil", args=[mk.pk])), "Belum ada kelas")

    def ikut_lagi(self, kelas, asesmen, skor, mahasiswa):
        from obe.models import Nilai, Pendaftaran
        from decimal import Decimal as D
        p = Pendaftaran.objects.create(mahasiswa=mahasiswa, kelas=kelas)
        for a, s in zip(asesmen, skor):
            Nilai.objects.create(pendaftaran=p, asesmen=a, skor=D(s))

    def test_capaian_per_mahasiswa(self):
        mk_a, a = self.buat_mk("A", 3, [("CPL-01", 3), ("CPL-01", 3)])
        mk_b, b_ = self.buat_mk("B", 2, [("CPL-01", 4)])
        m = self.mhs_baru("A1C024010", "Ahmad")
        self.ikut(mk_a, "20231", a, [80, 60], mahasiswa=m)
        self.ikut(mk_b, "20232", b_, [90], mahasiswa=m)
        r = self.client.get(reverse("obe:capaian", args=[self.kur.pk]) + "?nim=A1C024010")
        self.assertContains(r, "78,00")           # capaian terakumulasi CPL-01
        self.assertContains(r, "Tercapai")
        self.assertContains(r, "Belum ada nilai")  # CPL-02 tanpa mata kuliah rencana
        self.assertContains(r, "<svg")

    def test_capaian_per_angkatan(self):
        mk, a = self.buat_mk("A", 3, [("CPL-01", 3), ("CPL-01", 3)])
        self.ikut(mk, "20231", a, [80, 60], mahasiswa=self.mhs_baru("A1C024010"))   # 70, angkatan 2024
        self.ikut(mk, "20232", a, [40, 40], mahasiswa=self.mhs_baru("A1C023001"))   # 40, angkatan 2023
        url = reverse("obe:capaian_angkatan", args=[self.kur.pk])
        self.assertContains(self.client.get(url + "?angkatan=2024"), "1 dari 1")
        self.assertContains(self.client.get(url + "?angkatan=2023"), "0 dari 1")
        self.assertContains(self.client.get(url), "2024")   # bawaan: angkatan terbaru

    def test_capaian_per_kelas_dan_tautan(self):
        mk, a = self.buat_mk("A", 3, [("CPL-01", 2)])
        self.ikut(mk, "20231", a, [80], mahasiswa=self.mhs_baru("A1C024010"))
        r = self.client.get(reverse("obe:capaian_kelas", args=[self.kur.pk]))
        self.assertContains(r, "Lihat hasil")
        self.assertContains(self.client.get(reverse("obe:kurikulum", args=[self.kur.pk])), "Capaian CPL")
