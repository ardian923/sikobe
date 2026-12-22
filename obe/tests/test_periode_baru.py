"""Regresi periode, versi RPS, serta isolasi data penilaian antarkelas."""
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models.deletion import ProtectedError
from django.test import TestCase

from obe.models import (
    Asesmen, CPL, CPMK, Kelas, Kurikulum, Mahasiswa, MataKuliah, Nilai,
    Pendaftaran, Periode, Pertemuan, Prodi, RPS, SubCPMK,
)


class PeriodeRPSTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        prodi = Prodi.objects.create(kode="P", nama="Prodi")
        cls.kurikulum = Kurikulum.objects.create(prodi=prodi, tahun_mulai=2023)
        cls.kurikulum_lain = Kurikulum.objects.create(prodi=prodi, tahun_mulai=2024)
        cls.mk = MataKuliah.objects.create(kurikulum=cls.kurikulum, kode="MK1", nama="MK", sks=3)
        cls.periode = Periode.objects.create(kurikulum=cls.kurikulum, kode="20241")
        cls.periode_lain = Periode.objects.create(kurikulum=cls.kurikulum, kode="20242")
        cls.rps = RPS.objects.create(mata_kuliah=cls.mk, periode=cls.periode)

    def test_kode_periode_unik_per_kurikulum(self):
        Periode.objects.create(kurikulum=self.kurikulum_lain, kode=self.periode.kode)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Periode.objects.create(kurikulum=self.kurikulum, kode=self.periode.kode)

    def test_rps_unik_per_mata_kuliah_dan_periode(self):
        RPS.objects.create(mata_kuliah=self.mk, periode=self.periode_lain)
        mk_lain = MataKuliah.objects.create(kurikulum=self.kurikulum, kode="MK2", nama="MK lain", sks=2)
        RPS.objects.create(mata_kuliah=mk_lain, periode=self.periode)
        with self.assertRaises(IntegrityError), transaction.atomic():
            RPS.objects.create(mata_kuliah=self.mk, periode=self.periode)

    def test_rps_menolak_periode_kurikulum_berbeda(self):
        periode = Periode.objects.create(kurikulum=self.kurikulum_lain, kode="20241")
        with self.assertRaises(ValidationError) as error:
            RPS(mata_kuliah=self.mk, periode=periode).full_clean()
        self.assertIn("periode", error.exception.message_dict)

    def test_periode_terpakai_tidak_dapat_dihapus(self):
        with self.assertRaises(ProtectedError):
            self.periode.delete()
        self.assertTrue(RPS.objects.filter(pk=self.rps.pk).exists())

    def test_kelas_unik_per_rps_bukan_per_mata_kuliah(self):
        Kelas.objects.create(rps=self.rps, nama_kelas="A")
        rps_lain = RPS.objects.create(mata_kuliah=self.mk, periode=self.periode_lain)
        Kelas.objects.create(rps=rps_lain, nama_kelas="A")
        with self.assertRaises(IntegrityError), transaction.atomic():
            Kelas.objects.create(rps=self.rps, nama_kelas="A")

    def test_pertemuan_dan_cpmk_terisolasi_per_rps(self):
        rps_lain = RPS.objects.create(mata_kuliah=self.mk, periode=self.periode_lain)
        cpmk = CPMK.objects.create(rps=self.rps, kode="CPMK1", deskripsi="lama")
        CPMK.objects.create(rps=rps_lain, kode="CPMK1", deskripsi="baru")
        Pertemuan.objects.create(rps=self.rps, nomor=1, materi="lama")
        Pertemuan.objects.create(rps=rps_lain, nomor=1, materi="baru")
        self.assertEqual(list(self.rps.cpmk.values_list("deskripsi", flat=True)), ["lama"])
        self.assertEqual(list(rps_lain.pertemuan.values_list("materi", flat=True)), ["baru"])
        cpl = CPL.objects.create(kurikulum=self.kurikulum, kode="CPL1", deskripsi="CPL")
        sub = SubCPMK.objects.create(cpmk=cpmk, cpl=cpl, kode="S1", deskripsi="sub")
        with self.assertRaises(ValidationError):
            Pertemuan(rps=rps_lain, nomor=2, sub_cpmk=sub).full_clean()

    def test_nilai_tidak_boleh_memakai_asesmen_rps_periode_lain(self):
        rps_lain = RPS.objects.create(mata_kuliah=self.mk, periode=self.periode_lain)
        kelas = Kelas.objects.create(rps=rps_lain, nama_kelas="A")
        mahasiswa = Mahasiswa.objects.create(nim="A1C024001", nama="Mahasiswa", prodi=self.kurikulum.prodi)
        pendaftaran = Pendaftaran.objects.create(kelas=kelas, mahasiswa=mahasiswa)
        cpl = CPL.objects.create(kurikulum=self.kurikulum, kode="CPL1", deskripsi="CPL")
        cpmk = CPMK.objects.create(rps=self.rps, kode="CPMK1", deskripsi="CPMK")
        sub = SubCPMK.objects.create(cpmk=cpmk, cpl=cpl, kode="S1", deskripsi="sub")
        asesmen = Asesmen.objects.create(sub_cpmk=sub, jenis="tugas", persen_dalam_sub=100)
        with self.assertRaises(ValidationError):
            Nilai(pendaftaran=pendaftaran, asesmen=asesmen, skor=80).full_clean()
