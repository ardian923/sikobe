from obe.models import Periode, RPS
from collections import defaultdict
from decimal import Decimal as D
from unittest.mock import patch

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext

from obe.models import (Asesmen, CPL, CPMK, Kelas, Kurikulum, Mahasiswa, MataKuliah,
                        Nilai, Pendaftaran, Pertemuan, Prodi, RencanaCPLMK, SubCPMK)
from obe.services import bobot, hitung


def referensi(mahasiswa, kurikulum, periode=None):
    ambang = kurikulum.prodi.ambang_cpl
    batas = sorted({D(ambang), D(70), D(85)})
    nilai, cakupan = defaultdict(list), defaultdict(list)
    for m in mahasiswa:
        for r in hitung.capaian_mahasiswa(m, kurikulum, periode):
            cakupan[r['cpl']].append(r['cakupan'])
            if r['nilai_sementara'] is not None:
                nilai[r['cpl']].append(r['nilai_sementara'])
    hasil = []
    for cpl in kurikulum.cpl.all():
        n, c = nilai[cpl.kode], cakupan[cpl.kode]
        sebaran = [0] * (len(batas) + 1)
        for x in n:
            sebaran[sum(x >= b for b in batas)] += 1
        hasil.append({'cpl': cpl.kode, 'rata_nilai': sum(n, D(0)) / len(n) if n else None,
                      'rata_cakupan': sum(c, D(0)) / len(c) if c else None,
                      'tercapai': bobot.persen_tercapai(n, ambang), 'batas': batas,
                      'sebaran': sebaran})
    return hasil


class CapaianKelompokBatchTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        prodi = Prodi.objects.create(kode='P', nama='Prodi', ambang_cpl=70)
        cls.kurikulum = Kurikulum.objects.create(prodi=prodi, tahun_mulai=2024)
        c1 = CPL.objects.create(kurikulum=cls.kurikulum, kode='C1', deskripsi='')
        c2 = CPL.objects.create(kurikulum=cls.kurikulum, kode='C2', deskripsi='')
        CPL.objects.create(kurikulum=cls.kurikulum, kode='C3', deskripsi='')
        cls.mahasiswa = [Mahasiswa.objects.create(nim=str(i), nama=str(i), prodi=prodi) for i in range(4)]
        mk1 = MataKuliah.objects.create(kurikulum=cls.kurikulum, kode='M1', nama='Wajib', sks=3)
        mk2 = MataKuliah.objects.create(kurikulum=cls.kurikulum, kode='M2', nama='Pilihan', sks=2, jenis='P')
        mk3 = MataKuliah.objects.create(kurikulum=cls.kurikulum, kode='M3', nama='Tanpa sub', sks=2)
        for c, mk in [(c1, mk1), (c1, mk2), (c1, mk3), (c2, mk1)]:
            RencanaCPLMK.objects.create(cpl=c, mata_kuliah=mk)
        def sub(mk, cpl, kode, pertemuan):
            rps, _ = RPS.objects.get_or_create(mata_kuliah=mk, periode=Periode.objects.get_or_create(kurikulum=mk.kurikulum, kode="20241")[0])
            cp = CPMK.objects.create(rps=rps, cpl=cpl, kode=kode, deskripsi='')
            s = SubCPMK.objects.create(cpmk=cp, cpl=cpl, kode=kode, deskripsi='')
            for nomor in pertemuan:
                Pertemuan.objects.create(rps=rps, sub_cpmk=s, nomor=nomor)
            return Asesmen.objects.create(sub_cpmk=s, jenis='tugas', persen_dalam_sub=100)
        a1 = sub(mk1, c1, 'A', [1, 2])
        sub(mk1, c2, 'B', [])  # dukungan tanpa pertemuan -> tidak tersedia
        a2 = sub(mk2, c1, 'C', [1])
        def daftar(m, mk, periode, nama, asesmen=None, skor=None):
            periode_obj, _ = Periode.objects.get_or_create(kurikulum=mk.kurikulum, kode=periode)
            rps, dibuat = RPS.objects.get_or_create(mata_kuliah=mk, periode=periode_obj)
            if dibuat and mk.rps.exclude(pk=rps.pk).exists():
                from obe.views import _salin_rps
                _salin_rps(mk.rps.exclude(pk=rps.pk).first(), rps)
            kelas, _ = Kelas.objects.get_or_create(rps=rps, nama_kelas=nama)
            p = Pendaftaran.objects.create(mahasiswa=m, kelas=kelas)
            if asesmen is not None:
                asesmen = Asesmen.objects.get(sub_cpmk__cpmk__rps=rps, sub_cpmk__kode=asesmen.sub_cpmk.kode, jenis=asesmen.jenis)
                Nilai.objects.create(pendaftaran=p, asesmen=asesmen, skor=skor)
        daftar(cls.mahasiswa[0], mk1, '20241', 'A', a1, 95)
        daftar(cls.mahasiswa[0], mk1, '20242', 'A', a1, 60)
        daftar(cls.mahasiswa[0], mk1, '20242', 'B', a1, 80)  # PK terbesar menang
        daftar(cls.mahasiswa[0], mk2, '20242', 'A', a2, 90)
        daftar(cls.mahasiswa[1], mk1, '20241', 'A')  # skor kosong menjadi nol
        daftar(cls.mahasiswa[1], mk3, '20241', 'A')
        daftar(cls.mahasiswa[2], mk2, '20242', 'A', a2, 0)

    def test_setara_referensi(self):
        for periode in (None, '20241', '20242', ''):
            for daftar in ([], self.mahasiswa, [self.mahasiswa[0], self.mahasiswa[0], self.mahasiswa[1]], iter(self.mahasiswa)):
                daftar = list(daftar)
                with self.subTest(periode=periode, daftar=[m.pk for m in daftar]):
                    expected = referensi(daftar, self.kurikulum, periode)
                    with patch.object(hitung, 'capaian_mahasiswa', side_effect=AssertionError('N+1')):
                        self.assertEqual(hitung.capaian_kelompok(iter(daftar), self.kurikulum, periode), expected)

    def test_query_tidak_bertambah_per_mahasiswa(self):
        # Hilangkan query lazy prodi dari pengukuran.
        self.kurikulum.prodi
        with CaptureQueriesContext(connection) as satu:
            hitung.capaian_kelompok(self.mahasiswa[:1], self.kurikulum)
        with CaptureQueriesContext(connection) as banyak:
            hitung.capaian_kelompok(self.mahasiswa, self.kurikulum)
        self.assertEqual(len(satu), len(banyak))
        self.assertLessEqual(len(banyak), 6)
