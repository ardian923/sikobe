from obe.models import Periode, RPS
from copy import deepcopy
from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.test import TestCase

from obe.models import (Prodi, Kurikulum, MataKuliah, CPL, RencanaCPLMK, CPMK,
                        Pertemuan, PertemuanAsesmen, Kelas, Mahasiswa, Pendaftaran, Nilai)
from obe.services.ai_plan import validasi_rencana, simpan_rencana


class AIPlanTests(TestCase):
    def setUp(self):
        prodi = Prodi.objects.create(kode='P', nama='Prodi')
        kur = Kurikulum.objects.create(prodi=prodi, tahun_mulai=2023)
        self.mk = MataKuliah.objects.create(kurikulum=kur, kode='MK', nama='MK', sks=3)
        self.rps = RPS.objects.create(mata_kuliah=self.mk, periode=Periode.objects.create(kurikulum=self.mk.kurikulum, kode="20231"), deskripsi="deskripsi")
        cpl = CPL.objects.create(kurikulum=kur, kode='CPL1', deskripsi='CPL')
        RencanaCPLMK.objects.create(mata_kuliah=self.mk, cpl=cpl)
        self.payload = {'cpmk': [
            {'kode': f'C{i}', 'deskripsi': 'CPMK', 'cpl': 'CPL1',
             'sub': [{'kode': 'S1', 'deskripsi': 'Sub', 'asesmen': {'tugas': 40, 'uas': 60}}]}
            for i in range(1, 5)],
            'pertemuan': [{'nomor': n, 'sub': f'C{(n - 1) % 4 + 1}/S1', 'materi': 'Materi', 'asesmen': ['tugas']}
                          for n in range(1, 17)]}

    def test_cardinality_and_coverage_on_preview_and_save(self):
        for count in list(range(1, 7)) + [16]:
            while self.mk.rencana_cpl.count() < count:
                i = self.mk.rencana_cpl.count() + 1
                c = CPL.objects.create(kurikulum=self.mk.kurikulum, kode=f'CPL{i}', deskripsi='CPL')
                RencanaCPLMK.objects.create(mata_kuliah=self.mk, cpl=c)
            p = deepcopy(self.payload)
            total = max(4, count)
            p['cpmk'] = [deepcopy(self.payload['cpmk'][0]) for _ in range(total)]
            for i, c in enumerate(p['cpmk']):
                c['kode'] = f'C{i+1}'
                c['cpl'] = f'CPL{i % count + 1}'
            for i, meeting in enumerate(p['pertemuan']):
                meeting['sub'] = f'C{i % total + 1}/S1'
            validasi_rencana(self.mk, p)
            variants = []
            q = deepcopy(p); q['cpmk'].pop(); variants.append(q)
            q = deepcopy(p); q['cpmk'].append(deepcopy(q['cpmk'][0])); variants.append(q)
            q = deepcopy(p); q['cpmk'][0]['sub'] = []; variants.append(q)
            q = deepcopy(p); q['cpmk'][0]['sub'].append(deepcopy(q['cpmk'][0]['sub'][0])); variants.append(q)
            if count > 1:
                q = deepcopy(p)
                for c in q['cpmk']:
                    if c['cpl'] == f'CPL{count}': c['cpl'] = 'CPL1'
                variants.append(q)
            for q in variants:
                with self.subTest(count=count, variant=q), self.assertRaises(ValidationError):
                    validasi_rencana(self.mk, q)
                with self.assertRaises(ValidationError):
                    simpan_rencana(self.mk, q)
            self.assertFalse(self.rps.cpmk.exists())
        simpan_rencana(self.mk, p)
        self.assertEqual(self.rps.cpmk.count(), 16)

    def test_more_than_16_cpl_is_rejected_without_changes(self):
        for i in range(2, 18):
            c = CPL.objects.create(kurikulum=self.mk.kurikulum, kode=f'CPL{i}', deskripsi='CPL')
            RencanaCPLMK.objects.create(mata_kuliah=self.mk, cpl=c)
        for func in (validasi_rencana, simpan_rencana):
            with self.assertRaisesMessage(ValidationError, 'lebih dari 16 CPL'):
                func(self.mk, self.payload)
        self.assertEqual(self.mk.rencana_cpl.count(), 17)
        self.assertFalse(self.rps.cpmk.exists())
        self.assertFalse(self.rps.pertemuan.exists())

    def test_no_planned_cpl(self):
        self.mk.rencana_cpl.all().delete()
        with self.assertRaises(ValidationError):
            validasi_rencana(self.mk, self.payload)
        with self.assertRaises(ValidationError):
            simpan_rencana(self.mk, self.payload)

    def test_simpan_dan_default_kosong(self):
        kelas = Kelas.objects.create(rps=self.rps)
        Pertemuan.objects.create(rps=self.rps, nomor=1)
        simpan_rencana(self.mk, self.payload)
        self.assertEqual(self.rps.pertemuan.count(), 16)
        self.assertEqual(PertemuanAsesmen.objects.count(), 16)
        self.assertEqual(kelas.pk, Kelas.objects.get(pk=kelas.pk).pk)
        with self.assertRaises(ValidationError):
            simpan_rencana(self.mk, self.payload)

    def test_invalid(self):
        variants = []
        p = deepcopy(self.payload); p['pertemuan'].pop(); variants.append(p)
        p = deepcopy(self.payload); p['pertemuan'][0]['nomor'] = 2; variants.append(p)
        p = deepcopy(self.payload); p['cpmk'][0]['cpl'] = 'LAIN'; variants.append(p)
        p = deepcopy(self.payload); p['cpmk'][0]['cpl'] = ['CPL1']; variants.append(p)
        p = deepcopy(self.payload); p['cpmk'][0]['sub'][0]['asesmen']['tugas'] = 39; variants.append(p)
        p = deepcopy(self.payload); p['cpmk'][0]['sub'][0]['asesmen'] = {'lain': 100}; variants.append(p)
        p = deepcopy(self.payload); p['pertemuan'][0]['asesmen'] = ['quiz']; variants.append(p)
        p = deepcopy(self.payload); p['pertemuan'][0]['sub'] = 'S1'; variants.append(p)
        p = deepcopy(self.payload); p['cpmk'].append(deepcopy(p['cpmk'][0])); variants.append(p)
        p = deepcopy(self.payload); p['cpmk'][0]['sub'].append(deepcopy(p['cpmk'][0]['sub'][0])); variants.append(p)
        for p in variants:
            with self.subTest(payload=p), self.assertRaises(ValidationError):
                simpan_rencana(self.mk, p)
        self.assertFalse(self.rps.cpmk.exists())

    def test_existing_data_blocks_validation_and_save(self):
        Pertemuan.objects.create(rps=self.rps, nomor=1, materi='existing')
        validasi_rencana(self.mk, self.payload)  # Preview tetap tersedia.
        with self.assertRaises(ValidationError):
            simpan_rencana(self.mk, self.payload)
        self.assertEqual(self.rps.pertemuan.get().materi, 'existing')

    def test_rollback_on_failure(self):
        with patch('obe.services.ai_plan.PertemuanAsesmen.objects.create', side_effect=RuntimeError('failure')):
            with self.assertRaises(RuntimeError):
                simpan_rencana(self.mk, self.payload)
        self.assertFalse(self.rps.cpmk.exists())
        self.assertFalse(self.rps.pertemuan.exists())

    def test_existing_grades_of_class_block_even_if_other_course(self):
        other = MataKuliah.objects.create(kurikulum=self.mk.kurikulum, kode='OTHER', nama='Other', sks=1)
        cpl = self.mk.rencana_cpl.get().cpl
        c = CPMK.objects.create(rps=RPS.objects.create(mata_kuliah=other, periode=self.rps.periode), cpl=cpl, kode='C', deskripsi='C')
        from obe.models import SubCPMK, Asesmen
        sub = SubCPMK.objects.create(cpmk=c, cpl=cpl, kode='S', deskripsi='S')
        a = Asesmen.objects.create(sub_cpmk=sub, jenis='tugas', persen_dalam_sub=100)
        kelas = Kelas.objects.create(rps=self.rps)
        m = Mahasiswa.objects.create(nim='1', nama='M', prodi=self.mk.kurikulum.prodi)
        daftar = Pendaftaran.objects.create(mahasiswa=m, kelas=kelas)
        Nilai.objects.bulk_create([Nilai(pendaftaran=daftar, asesmen=a, skor=70)])  # Simulasikan data lama yang tidak konsisten.
        with self.assertRaises(ValidationError):
            simpan_rencana(self.mk, self.payload)
        self.assertEqual(Nilai.objects.count(), 1)
