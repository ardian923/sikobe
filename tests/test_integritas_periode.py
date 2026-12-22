from django.core.exceptions import ValidationError
from django.test import TestCase

from obe.models import (Asesmen, CPL, CPMK, Kelas, Kurikulum, Mahasiswa,
                        MataKuliah, Nilai, Pendaftaran, Pertemuan,
                        PertemuanAsesmen, Periode, Prodi, RPS, SubCPMK)


class IntegritasPeriodeTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        prodi = Prodi.objects.create(kode='IF', nama='Informatika')
        kur = Kurikulum.objects.create(prodi=prodi, tahun_mulai=2024)
        lain = Kurikulum.objects.create(prodi=prodi, tahun_mulai=2025)
        cls.mk = MataKuliah.objects.create(kurikulum=kur, kode='MK', nama='MK', sks=3)
        cls.p1 = Periode.objects.create(kurikulum=kur, kode='20241')
        cls.p2 = Periode.objects.create(kurikulum=kur, kode='20242')
        cls.p_lain = Periode.objects.create(kurikulum=lain, kode='20251')
        cls.r1 = RPS.objects.create(mata_kuliah=cls.mk, periode=cls.p1)
        cls.r2 = RPS.objects.create(mata_kuliah=cls.mk, periode=cls.p2)
        cpl = CPL.objects.create(kurikulum=kur, kode='CPL', deskripsi='CPL')
        cls.subs = []
        cls.asesmen = []
        for r in (cls.r1, cls.r2):
            c = CPMK.objects.create(rps=r, cpl=cpl, kode='C', deskripsi='C')
            sub = SubCPMK.objects.create(cpmk=c, cpl=cpl, kode='S', deskripsi='S')
            cls.subs.append(sub)
            cls.asesmen.append(Asesmen.objects.create(sub_cpmk=sub, jenis='tugas', persen_dalam_sub=100))
        kelas = Kelas.objects.create(rps=cls.r1)
        m = Mahasiswa.objects.create(nim='1234', nama='M', prodi=prodi)
        cls.daftar = Pendaftaran.objects.create(kelas=kelas, mahasiswa=m)

    def test_rps_rejects_mismatched_curriculum_on_create_and_update(self):
        with self.assertRaises(ValidationError):
            RPS.objects.create(mata_kuliah=self.mk, periode=self.p_lain)
        self.r1.periode = self.p_lain
        with self.assertRaises(ValidationError):
            self.r1.save()
        self.r1.refresh_from_db()
        self.assertEqual(self.r1.periode_id, self.p1.pk)

    def test_pertemuan_create_update_and_null(self):
        with self.assertRaises(ValidationError):
            Pertemuan.objects.create(rps=self.r1, nomor=1, sub_cpmk=self.subs[1])
        p = Pertemuan.objects.create(rps=self.r1, nomor=1, sub_cpmk=self.subs[0])
        p.sub_cpmk = self.subs[1]
        with self.assertRaises(ValidationError):
            p.save()
        p.refresh_from_db()
        self.assertEqual(p.sub_cpmk_id, self.subs[0].pk)
        p.sub_cpmk = None
        p.save()

    def test_tanda_and_nilai_reject_other_rps(self):
        p = Pertemuan.objects.create(rps=self.r1, nomor=1, sub_cpmk=self.subs[0])
        with self.assertRaises(ValidationError):
            PertemuanAsesmen.objects.create(pertemuan=p, asesmen=self.asesmen[1])
        tanda = PertemuanAsesmen.objects.create(pertemuan=p, asesmen=self.asesmen[0])
        tanda.asesmen = self.asesmen[1]
        with self.assertRaises(ValidationError):
            tanda.save()
        with self.assertRaises(ValidationError):
            Nilai.objects.create(pendaftaran=self.daftar, asesmen=self.asesmen[1], skor=10)
        nilai = Nilai.objects.create(pendaftaran=self.daftar, asesmen=self.asesmen[0], skor=10)
        nilai.asesmen = self.asesmen[1]
        with self.assertRaises(ValidationError):
            nilai.save()
        nilai.refresh_from_db()
        self.assertEqual(nilai.asesmen_id, self.asesmen[0].pk)

    def test_bulk_create_and_raw_save_are_not_intercepted(self):
        Pertemuan.objects.bulk_create([Pertemuan(rps=self.r1, nomor=1)])
        self.assertTrue(Pertemuan.objects.filter(rps=self.r1, nomor=1).exists())
        # Deserialisasi/migrasi menggunakan save_base(raw=True), bukan save().
        r = RPS(mata_kuliah=self.mk, periode=self.p_lain)
        r.save_base(raw=True)
        self.assertTrue(RPS.objects.filter(pk=r.pk).exists())
