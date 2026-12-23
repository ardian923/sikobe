from obe.models import Periode, RPS
import json,os
from unittest.mock import patch
from cryptography.fernet import Fernet
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from obe.models import AIConfiguration, CPL, Kurikulum, MataKuliah, Prodi, RencanaCPLMK

class TestAIViews(TestCase):
    def setUp(self):
        self.env=patch.dict(os.environ,{'OBE_AI_ENCRYPTION_KEY':Fernet.generate_key().decode()});self.env.start();self.addCleanup(self.env.stop)
        self.u=get_user_model().objects.create_user('dosen',password='x'); self.client.force_login(self.u)
        cfg=AIConfiguration(user=self.u,provider='openai',model='gpt-4o-mini');cfg.set_api_key('secret');cfg.save()
        p=Prodi.objects.create(kode='P',nama='P');k=Kurikulum.objects.create(prodi=p,tahun_mulai=2024)
        self.mk=MataKuliah.objects.create(kurikulum=k,kode='MK',nama='Matakuliah',sks=2,deskripsi='deskripsi')
        self.rps = RPS.objects.create(mata_kuliah=self.mk, periode=Periode.objects.create(kurikulum=self.mk.kurikulum, kode="20231"), deskripsi="deskripsi")
        c=CPL.objects.create(kurikulum=k,kode='C1',deskripsi='CPL');RencanaCPLMK.objects.create(cpl=c,mata_kuliah=self.mk)
        self.plan={'cpmk':[{'kode':f'CP{i}','deskripsi':'x','cpl':'C1','sub':[{'kode':f'S{i}','deskripsi':'x','asesmen':{'tugas':100}}]} for i in range(1,5)], 'pertemuan':[{'nomor':i,'sub':f'CP{(i-1)%4+1}/S{(i-1)%4+1}','materi':'materi','asesmen':['tugas']} for i in range(1,17)]}
    @patch('obe.ai_views.ai_provider.buat_deskripsi',return_value='Teks deskripsi')
    def test_deskripsi_tidak_menyimpan(self,mock):
        r=self.client.post(reverse('obe:ai_deskripsi',args=[self.mk.pk]),{'setuju':'1'});self.assertEqual(r.json()['deskripsi'],'Teks deskripsi');self.rps.refresh_from_db();self.assertEqual(self.rps.deskripsi,'deskripsi')
    @patch('obe.ai_views.ai_provider.buat_rencana')
    def test_draf_dan_simpan(self,mock):
        mock.return_value=self.plan
        r=self.client.post(reverse('obe:ai_generate',args=[self.mk.pk]),{'setuju':'1'});self.assertEqual(r.status_code,302);self.assertFalse(self.rps.cpmk.exists())
        u=reverse('obe:ai_preview',args=[self.mk.pk]);self.assertContains(self.client.get(u),'Pratinjau rencana')
        r=self.client.post(u,{'rencana':json.dumps(self.plan)});self.assertEqual(r.status_code,302);self.assertEqual(self.rps.cpmk.count(),4)
        self.client.post(reverse('obe:ai_generate',args=[self.mk.pk]),{'setuju':'1'});self.assertEqual(mock.call_count,1)

    def test_tombol_ai_sesuai_status_dan_rps_terpilih(self):
        url = reverse('obe:rps_cpmk', args=[self.mk.pk])
        page = self.client.get(url, {'rps': self.rps.pk})
        self.assertContains(page, 'Bantuan AI')
        self.assertContains(page, f'?rps={self.rps.pk}')
        self.assertTrue(page.context['ai_rencana_kosong'])
        self.rps.cpmk.create(kode='A', deskripsi='Ada')
        page = self.client.get(url, {'rps': self.rps.pk})
        self.assertFalse(page.context['ai_rencana_kosong'])
        self.assertContains(page, 'Rencana sudah berisi data')
        self.client.logout()
        self.assertContains(self.client.get(url, {'rps': self.rps.pk}), 'Masuk terlebih dahulu')

    @patch('obe.ai_views.ai_provider.buat_rencana')
    def test_draf_terikat_rps_ketika_tab_lain_pilih_periode(self, mock):
        mock.return_value = self.plan
        lain = RPS.objects.create(mata_kuliah=self.mk, periode=Periode.objects.create(kurikulum=self.mk.kurikulum, kode='20232'), deskripsi='lain')
        generated = self.client.post(reverse('obe:ai_generate', args=[self.mk.pk]) + f'?rps={self.rps.pk}', {'setuju': '1'})
        self.assertIn(f'rps={self.rps.pk}', generated.url)
        self.client.get(reverse('obe:rps_cpmk', args=[self.mk.pk]), {'rps': lain.pk})
        preview = self.client.get(generated.url)
        self.assertContains(preview, 'Pratinjau rencana')
        self.client.get(reverse('obe:rps_cpmk', args=[self.mk.pk]), {'rps': lain.pk})
        self.client.post(reverse('obe:ai_preview', args=[self.mk.pk]), {'rps': self.rps.pk, 'rencana': json.dumps(self.plan)})
        self.assertEqual(self.rps.cpmk.count(), 4)
        self.assertFalse(lain.cpmk.exists())

    @patch('obe.ai_views.ai_provider.buat_deskripsi', return_value='Deskripsi AI')
    def test_deskripsi_ai_dan_simpan_terikat_periode(self, mock):
        lain = RPS.objects.create(mata_kuliah=self.mk, periode=Periode.objects.create(kurikulum=self.mk.kurikulum, kode='20232'), deskripsi='periode lain')
        page = self.client.get(reverse('obe:rps_cpl', args=[self.mk.pk]), {'rps': self.rps.pk})
        self.assertContains(page, 'id="ai-deskripsi"')
        self.assertContains(page, f'name="rps" value="{self.rps.pk}"')
        self.client.get(reverse('obe:rps_cpl', args=[self.mk.pk]), {'rps': lain.pk})
        result = self.client.post(reverse('obe:ai_deskripsi', args=[self.mk.pk]) + f'?rps={self.rps.pk}', {'setuju': '1'})
        self.assertEqual(result.json()['deskripsi'], 'Deskripsi AI')
        self.rps.refresh_from_db()
        self.assertEqual(self.rps.deskripsi, 'deskripsi')
        self.client.get(reverse('obe:rps_cpl', args=[self.mk.pk]), {'rps': lain.pk})
        self.client.post(reverse('obe:rps_cpl', args=[self.mk.pk]), {'rps': self.rps.pk, 'deskripsi': 'Deskripsi AI'})
        self.rps.refresh_from_db(); lain.refresh_from_db()
        self.assertEqual(self.rps.deskripsi, 'Deskripsi AI')
        self.assertEqual(lain.deskripsi, 'periode lain')

    def test_deskripsi_tanpa_kunci_nonaktif(self):
        AIConfiguration.objects.filter(user=self.u).delete()
        page = self.client.get(reverse('obe:rps_cpl', args=[self.mk.pk]), {'rps': self.rps.pk})
        self.assertContains(page, 'Atur API key terlebih dahulu')
        self.assertContains(page, 'id="ai-deskripsi" class="btn btn-outline btn-sm" disabled')
