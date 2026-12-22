from decimal import Decimal
from io import BytesIO

from django.test import TestCase
from docx import Document

from obe.models import (Asesmen, CPL, CPMK, Kelas, Kurikulum, Mahasiswa,
                        MataKuliah, Nilai, Pendaftaran, Periode, Pertemuan,
                        Prodi, RencanaCPLMK, RPS, SubCPMK)
from obe.services import hitung, portofolio, rps, soal_ujian


class IntegrasiPeriodeTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        prodi = Prodi.objects.create(kode='P', nama='Prodi', ambang_cpl=80, ambang_sub_cpmk=70)
        cls.kur = Kurikulum.objects.create(prodi=prodi, tahun_mulai=2024)
        cpl = CPL.objects.create(kurikulum=cls.kur, kode='C1', deskripsi='CPL')
        cls.mk = MataKuliah.objects.create(kurikulum=cls.kur, kode='MK', nama='Kuliah', sks=2)
        RencanaCPLMK.objects.create(cpl=cpl, mata_kuliah=cls.mk)
        cls.mhs = Mahasiswa.objects.create(nim='001', nama='M', prodi=prodi)
        cls.kelas, cls.subs = [], []
        # PK periode sengaja berlawanan dengan urutan kode.
        for kode, nilai in [('20242', 60), ('20241', 90)]:
            periode = Periode.objects.create(kurikulum=cls.kur, kode=kode)
            r = RPS.objects.create(mata_kuliah=cls.mk, periode=periode, deskripsi=kode)
            cp = CPMK.objects.create(rps=r, cpl=cpl, kode='CP1', deskripsi=kode)
            sub = SubCPMK.objects.create(cpmk=cp, cpl=cpl, kode='S1', deskripsi=kode)
            asesmen = Asesmen.objects.create(sub_cpmk=sub, jenis='uts', persen_dalam_sub=100)
            Pertemuan.objects.create(rps=r, nomor=1, materi=kode, sub_cpmk=sub)
            k = Kelas.objects.create(rps=r, nama_kelas='A')
            p = Pendaftaran.objects.create(kelas=k, mahasiswa=cls.mhs)
            Nilai.objects.create(pendaftaran=p, asesmen=asesmen, skor=nilai)
            cls.kelas.append(k); cls.subs.append(sub)

    def test_urutan_dan_filter_periode(self):
        self.assertEqual(hitung.capaian_mahasiswa(self.mhs, self.kur)[0]['nilai_sementara'], Decimal(60))
        self.assertEqual(hitung.capaian_mahasiswa(self.mhs, self.kur, '20241')[0]['nilai_sementara'], Decimal(90))
        self.assertEqual(hitung.capaian_kelompok([self.mhs], self.kur, '20241')[0]['rata_nilai'], Decimal(90))
        self.assertEqual(hitung.capaian_kelompok([self.mhs], self.kur)[0]['rata_nilai'], Decimal(60))

    def test_ekspor_dan_kelas_terisolasi(self):
        for k, sub, nilai in zip(self.kelas, self.subs, (60, 90)):
            self.assertEqual(hitung.hitung_kelas(k)[0].nilai_mk, Decimal(nilai))
            self.assertEqual(rps.data_rps(k)['cpmk'][0]['deskripsi'], k.rps.periode.kode)
            self.assertEqual(rps.data_mbz(k)['cpmk'][0]['sub'][0]['deskripsi'], k.rps.periode.kode)
            self.assertEqual(soal_ujian.data_soal(k, 'uts')[0][0]['deskripsi'], k.rps.periode.kode)
        with self.assertRaises(ValueError):
            hitung.muat_sub(self.mk)

    def test_portofolio_ambang_prodi(self):
        doc = Document(BytesIO(portofolio.buat(self.kelas[0])))
        paragraphs = [p.text for p in doc.paragraphs]
        self.assertTrue(any('Ambang ketercapaian individu: 80,00' in p for p in paragraphs))
        self.assertTrue(any('Ambang ketercapaian individu: 70,00' in p for p in paragraphs))
        self.assertIn('0 (0.00%)', doc.tables[6].cell(1, 5).text)
        self.assertIn('0 (0.00%)', doc.tables[10].cell(1, 5).text)

    def test_pertemuan_lintas_rps_tidak_dianggap_valid(self):
        p = self.kelas[0].rps.pertemuan.get()
        Pertemuan.objects.filter(pk=p.pk).update(sub_cpmk=self.subs[1])
        self.assertTrue(rps.masalah_unduh(self.kelas[0]))
        self.assertEqual(rps.data_rps(self.kelas[0])['mingguan'][0]['sub'], '')

    def test_capaian_lintas_mk_dan_kelas_pada_periode_sama(self):
        cpl = self.kur.cpl.get(kode='C1')
        mk = MataKuliah.objects.create(kurikulum=self.kur, kode='MK2', nama='MK 2', sks=3)
        RencanaCPLMK.objects.create(cpl=cpl, mata_kuliah=mk)
        r = RPS.objects.create(mata_kuliah=mk, periode=self.kelas[0].rps.periode)
        cp = CPMK.objects.create(rps=r, cpl=cpl, kode='CP2', deskripsi='')
        sub = SubCPMK.objects.create(cpmk=cp, cpl=cpl, kode='S2', deskripsi='')
        a = Asesmen.objects.create(sub_cpmk=sub, jenis='tugas', persen_dalam_sub=100)
        Pertemuan.objects.create(rps=r, nomor=1, sub_cpmk=sub)
        k = Kelas.objects.create(rps=r, nama_kelas='A')
        p = Pendaftaran.objects.create(kelas=k, mahasiswa=self.mhs)
        Nilai.objects.create(pendaftaran=p, asesmen=a, skor=80)
        result = hitung.capaian_mahasiswa(self.mhs, self.kur)[0]
        self.assertEqual(result['cakupan'], Decimal(100))
        self.assertEqual(result['nilai_sementara'], Decimal(72))
        self.assertEqual(hitung.capaian_kelompok([self.mhs], self.kur)[0]['rata_nilai'], Decimal(72))
        k2 = Kelas.objects.create(rps=r, nama_kelas='B')
        p2 = Pendaftaran.objects.create(kelas=k2, mahasiswa=self.mhs)
        Nilai.objects.create(pendaftaran=p2, asesmen=a, skor=30)
        self.assertEqual(hitung.hitung_kelas(k)[0].nilai_mk, Decimal(80))
        self.assertEqual(hitung.hitung_kelas(k2)[0].nilai_mk, Decimal(30))
        self.assertEqual(hitung.capaian_mahasiswa(self.mhs, self.kur)[0]['nilai_sementara'], Decimal(42))
