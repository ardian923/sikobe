"""Test alur nilai (butuh Django): template, unggah, pratinjau, simpan, dan tabel."""
from decimal import Decimal as D
from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from openpyxl import load_workbook

from obe.models import Mahasiswa, Nilai, Pendaftaran
from obe.tests.test_hitung import Dasar


class TestAlurNilai(Dasar):
    def setUp(self):
        super().setUp()
        # dua Sub-CPMK, masing-masing asesmen 'tugas' 100% dan 2 pertemuan
        self.mk, self.ases = self.buat_mk("MK", 3, [("CPL-01", 2), ("CPL-02", 2)])
        from obe.models import Kelas
        self.kelas = Kelas.objects.create(mata_kuliah=self.mk, periode="20232", nama_kelas="A")

    def template_terisi(self, baris):
        isi = self.client.get(reverse("obe:kelas_template", args=[self.kelas.pk])).content
        wb = load_workbook(BytesIO(isi))
        for b in baris:
            wb["Nilai"].append(b)
        buf = BytesIO()
        wb.save(buf)
        return SimpleUploadedFile("nilai.xlsx", buf.getvalue())

    def unggah(self, baris):
        return self.client.post(reverse("obe:kelas_unggah", args=[self.kelas.pk]), {"berkas": self.template_terisi(baris)})

    def test_template_dapat_diunduh_dan_halaman_tampil(self):
        r = self.client.get(reverse("obe:kelas_template", args=[self.kelas.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.client.get(reverse("obe:kelas", args=[self.kelas.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("obe:kelas_daftar", args=[self.mk.pk])).status_code, 200)

    def test_unggah_pratinjau_simpan(self):
        r = self.unggah([["2201001", "Ahmad", 85, 70], ["2201002", "Bella", 60, None]])
        self.assertRedirects(r, reverse("obe:kelas_pratinjau", args=[self.kelas.pk]))
        self.assertContains(self.client.get(r.url), "sel kosong")
        self.assertEqual(Nilai.objects.count(), 0)  # belum disimpan sebelum konfirmasi
        self.client.post(reverse("obe:kelas_simpan", args=[self.kelas.pk]))
        self.assertEqual(Mahasiswa.objects.filter(nim__in=["2201001", "2201002"]).count(), 2)
        self.assertEqual(Pendaftaran.objects.filter(kelas=self.kelas).count(), 2)
        self.assertEqual(Nilai.objects.get(pendaftaran__mahasiswa_id="2201001", asesmen=self.ases[0]).skor, D(85))
        self.assertEqual(Nilai.objects.filter(pendaftaran__mahasiswa_id="2201002").count(), 1)  # sel kosong tidak disimpan
        hal = self.client.get(reverse("obe:kelas", args=[self.kelas.pk]))
        self.assertContains(hal, "Nilai per Sub-CPMK")
        self.assertContains(hal, "Ahmad")

    def test_unggah_ditolak_bila_ada_galat(self):
        r = self.unggah([["2201001", "Ahmad", 150, 70]])
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "0 sampai 100")
        self.assertEqual(Nilai.objects.count(), 0)

    def test_mahasiswa_baru_wajib_bernama(self):
        r = self.unggah([["2201009", "", 80, 80]])
        self.assertContains(r, "nama wajib diisi")

    def test_unggah_ulang_menimpa_dan_sel_kosong_menghapus(self):
        self.unggah([["2201001", "Ahmad", 85, 70]])
        self.client.post(reverse("obe:kelas_simpan", args=[self.kelas.pk]))
        # template berikutnya sudah berisi peserta dan nilai lama
        wb = load_workbook(BytesIO(self.client.get(reverse("obe:kelas_template", args=[self.kelas.pk])).content))
        ws = wb["Nilai"]
        self.assertEqual((ws["A2"].value, ws["C2"].value, ws["D2"].value), ("2201001", 85, 70))
        ws["C2"] = 90
        ws["D2"] = None
        buf = BytesIO()
        wb.save(buf)
        self.client.post(reverse("obe:kelas_unggah", args=[self.kelas.pk]),
                         {"berkas": SimpleUploadedFile("nilai.xlsx", buf.getvalue())})
        self.client.post(reverse("obe:kelas_simpan", args=[self.kelas.pk]))
        self.assertEqual(Nilai.objects.get(asesmen=self.ases[0]).skor, D(90))
        self.assertFalse(Nilai.objects.filter(asesmen=self.ases[1]).exists())

    def test_unggahan_kedaluwarsa_bila_rencana_berubah(self):
        berkas = self.template_terisi([["2201001", "Ahmad", 85, 70]])
        from obe.models import Asesmen  # ubah rencana: tambah asesmen UTS pada Sub-CPMK pertama
        self.ases[0].persen_dalam_sub = D(60)
        self.ases[0].save()
        Asesmen.objects.create(sub_cpmk=self.ases[0].sub_cpmk, jenis="uts", persen_dalam_sub=D(40))
        r = self.client.post(reverse("obe:kelas_unggah", args=[self.kelas.pk]), {"berkas": berkas})
        self.assertContains(r, "sudah berubah")
