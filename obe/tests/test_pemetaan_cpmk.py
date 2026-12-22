from obe.models import Periode, RPS
from django.test import TestCase
from django.db.migrations.executor import MigrationExecutor
from django.db import connection
from django.test import TransactionTestCase

from obe.forms import CPMKForm, SubCPMKForm
from obe.models import Prodi, Kurikulum, MataKuliah, CPL, RencanaCPLMK, CPMK, SubCPMK


class PemetaanCPMKTests(TestCase):
    def setUp(self):
        p = Prodi.objects.create(kode='P', nama='Prodi')
        k = Kurikulum.objects.create(prodi=p, tahun_mulai=2023)
        self.mk = MataKuliah.objects.create(kurikulum=k, kode='MK', nama='MK', sks=2)
        self.rps = RPS.objects.create(mata_kuliah=self.mk, periode=Periode.objects.create(kurikulum=self.mk.kurikulum, kode="20231"), deskripsi="deskripsi")
        self.a = CPL.objects.create(kurikulum=k, kode='A', deskripsi='A')
        self.b = CPL.objects.create(kurikulum=k, kode='B', deskripsi='B')
        self.luar = CPL.objects.create(kurikulum=k, kode='C', deskripsi='C')
        for c in (self.a, self.b):
            RencanaCPLMK.objects.create(cpl=c, mata_kuliah=self.mk)
        self.cpmk = CPMK.objects.create(rps=self.rps, kode='CP', deskripsi='CP', cpl=self.a)
        self.sub = SubCPMK.objects.create(cpmk=self.cpmk, cpl=self.a, kode='S', deskripsi='S')

    def test_cpmk_hanya_rencana_dan_sinkron(self):
        form = CPMKForm({'kode': 'CP', 'deskripsi': 'CP', 'cpl': self.luar.pk}, instance=self.cpmk)
        self.assertFalse(form.is_valid())
        form = CPMKForm({'kode': 'CP', 'deskripsi': 'CP', 'cpl': self.b.pk}, instance=self.cpmk)
        self.assertTrue(form.is_valid(), form.errors)
        form.save()
        self.sub.refresh_from_db()
        self.assertEqual(self.sub.cpl_id, self.b.pk)

    def test_sub_mengikuti_induk_dan_menolak_induk_tanpa_cpl(self):
        form = SubCPMKForm({'kode': 'S2', 'deskripsi': 'S2', 'cpmk': self.cpmk.pk, 'cpl': self.b.pk}, rps=self.rps)
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.save().cpl_id, self.a.pk)
        self.cpmk.cpl = None
        self.cpmk.save()
        form = SubCPMKForm({'kode': 'S3', 'deskripsi': 'S3', 'cpmk': self.cpmk.pk}, rps=self.rps)
        self.assertFalse(form.is_valid())

    def test_konflik_terlihat(self):
        self.sub.cpl = self.b
        self.sub.save()
        response = self.client.get(f'/mk/{self.mk.pk}/rps/cpmk/')
        # Route name avoids coupling to URL structure.
        from django.urls import reverse
        response = self.client.get(reverse('obe:rps_cpmk', args=[self.mk.pk]))
        self.assertContains(response, 'Konflik CPL Sub-CPMK')


class MigrasiPemetaanTests(TransactionTestCase):
    def test_migrasi_konservatif(self):
        executor = MigrationExecutor(connection)
        executor.migrate([('obe', '0003_sdgs_cpl_sdgs')])
        apps = executor.loader.project_state([('obe', '0003_sdgs_cpl_sdgs')]).apps
        P, K, M, C, R, CP, S = (apps.get_model('obe', n) for n in ('Prodi', 'Kurikulum', 'MataKuliah', 'CPL', 'RencanaCPLMK', 'CPMK', 'SubCPMK'))
        p = P.objects.create(kode='P', nama='P'); k = K.objects.create(prodi=p, tahun_mulai=2023)
        mk = M.objects.create(kurikulum=k, kode='M', nama='M', sks=2)
        a = C.objects.create(kurikulum=k, kode='A', deskripsi='A'); b = C.objects.create(kurikulum=k, kode='B', deskripsi='B')
        R.objects.create(cpl=a, mata_kuliah=mk)
        cps = [CP.objects.create(mata_kuliah=mk, kode=str(i), deskripsi='x') for i in range(4)]
        for cp, c, kode in ((cps[0], a, '1'), (cps[1], a, '1'), (cps[1], b, '2'), (cps[2], b, '1')):
            S.objects.create(cpmk=cp, cpl=c, kode=kode, deskripsi='x')
        executor = MigrationExecutor(connection); executor.migrate([('obe', '0004_cpmk_cpl')])
        CP2 = executor.loader.project_state([('obe', '0004_cpmk_cpl')]).apps.get_model('obe', 'CPMK')
        self.assertEqual([CP2.objects.get(pk=x.pk).cpl_id for x in cps], [a.pk, None, None, None])
