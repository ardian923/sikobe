from obe.models import Periode, RPS
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from obe.models import Prodi, Kurikulum, MataKuliah, Pertemuan, CPL, CPMK, SubCPMK, Asesmen
from obe.services import ai_rps


class AIRPSTests(TestCase):
    def setUp(self):
        prodi = Prodi.objects.create(kode='P', nama='Prodi')
        kur = Kurikulum.objects.create(prodi=prodi, tahun_mulai=2024)
        self.mk = MataKuliah.objects.create(kurikulum=kur, kode='MK', nama='Kuliah', sks=2)
        self.rps = RPS.objects.create(mata_kuliah=self.mk, periode=Periode.objects.create(kurikulum=self.mk.kurikulum, kode="20231"), deskripsi="deskripsi")
        cpl = CPL.objects.create(kurikulum=kur, kode='CPL', deskripsi='Capaian')
        cpmk = CPMK.objects.create(rps=self.rps, cpl=cpl, kode='CP', deskripsi='Capaian')
        self.sub = SubCPMK.objects.create(cpmk=cpmk, cpl=cpl, kode='SUB', deskripsi='Tujuan')
        self.p = Pertemuan.objects.create(rps=self.rps, nomor=1, materi='Awal', sub_cpmk=self.sub)
        self.user = get_user_model().objects.create_user(username='test', password='test')
        self.client.force_login(self.user)
        self.url = reverse('obe:ai_rps_generate', args=[self.mk.pk])

    def row(self):
        return {'id': self.p.pk, **{f: 'Isi' for f in ai_rps.FIELDS}}

    def test_consent_and_empty_target_no_provider(self):
        with patch('obe.ai_rps_views._context') as ctx:
            self.assertEqual(self.client.post(self.url).status_code, 400)
            self.p.indikator = 'Sudah ada'; self.p.save()
            self.client.post(self.url, {'setuju': '1'})
            ctx.assert_not_called()

    def test_snapshot_stale_and_existing_field_never_overwritten(self):
        snapshot = ai_rps.masukan(self.mk)
        self.p.materi = 'Berubah'; self.p.save()
        with self.assertRaises(ValidationError):
            ai_rps.simpan(self.mk, [self.row()], {self.p.pk}, snapshot)
        self.p.refresh_from_db(); self.assertEqual(self.p.indikator, '')
        snapshot = ai_rps.masukan(self.mk)
        self.p.aktivitas_daring = 'Lama'; self.p.save()
        with self.assertRaises(ValidationError):
            ai_rps.simpan(self.mk, [self.row()], {self.p.pk}, snapshot)
        self.p.refresh_from_db(); self.assertEqual(self.p.aktivitas_daring, 'Lama')

    def test_validation_and_explicit_save(self):
        snapshot = ai_rps.masukan(self.mk)
        row = self.row(); row['indikator'] = 'x' * 5001
        with self.assertRaises(ValidationError):
            ai_rps.simpan(self.mk, [row], {self.p.pk}, snapshot)
        ai_rps.simpan(self.mk, [self.row()], {self.p.pk}, snapshot)
        self.p.refresh_from_db(); self.assertEqual(self.p.indikator, 'Isi')

    def test_preview_edit_and_cancel(self):
        data = ai_rps.masukan(self.mk)
        with patch('obe.ai_rps_views._context', return_value=(object(), {})), patch('obe.ai_rps_views.ai_rps.buat', return_value=[self.row()]):
            response = self.client.post(self.url, {'setuju': '1'})
        self.assertEqual(response.status_code, 302)
        preview = reverse('obe:ai_rps_preview', args=[self.mk.pk])
        self.assertContains(self.client.get(preview), '<textarea', html=False)
        self.p.refresh_from_db(); self.assertEqual(self.p.indikator, '')
        self.client.post(preview, {'batal': '1'})
        self.p.refresh_from_db(); self.assertEqual(self.p.indikator, '')

    def test_target_requires_materi_and_sub_and_sub_text(self):
        Pertemuan.objects.create(rps=self.rps, nomor=2, materi=' ', sub_cpmk=self.sub)
        Pertemuan.objects.create(rps=self.rps, nomor=3, materi='Materi')
        self.assertEqual([r['id'] for r in ai_rps.masukan(self.mk)['pertemuan']], [self.p.pk])
        self.sub.deskripsi = '  '; self.sub.save()
        with patch('obe.ai_rps_views._context') as ctx:
            self.client.post(self.url, {'setuju': '1'})
            ctx.assert_not_called()

    def test_only_positive_assessment_from_sub(self):
        Asesmen.objects.create(sub_cpmk=self.sub, jenis='tugas', persen_dalam_sub=50)
        Asesmen.objects.create(sub_cpmk=self.sub, jenis='quiz', persen_dalam_sub=0)
        data = ai_rps.masukan(self.mk)
        self.assertEqual(data['pertemuan'][0]['asesmen_rencana'], [{'jenis': 'tugas', 'persen': '50.00'}])
        self.assertTrue(data['tanpa_data_mahasiswa'])

    def test_typo_field_response_fails_safely(self):
        import json
        from types import SimpleNamespace
        data = ai_rps.masukan(self.mk)
        row = self.row(); row['indikatr'] = row.pop('indikator')
        with patch('obe.services.ai_rps.ai_provider._config', return_value='key'), patch('obe.services.ai_rps.ai_provider._call', return_value=json.dumps({'pertemuan': [row]})):
            with self.assertRaisesMessage(ValidationError, 'Respons AI tidak sesuai format'):
                ai_rps.buat(SimpleNamespace(provider='openai', model='model'), {}, data)

    def test_context_removed_after_draft_cannot_save(self):
        snapshot = ai_rps.masukan(self.mk)
        self.p.sub_cpmk = None; self.p.save()
        with self.assertRaises(ValidationError):
            ai_rps.simpan(self.mk, [self.row()], {self.p.pk}, snapshot)
        self.p.refresh_from_db(); self.assertEqual(self.p.indikator, '')

    def test_whitespace_detail_is_not_target(self):
        self.p.indikator = '   '; self.p.save()
        with patch('obe.ai_rps_views._context') as ctx:
            self.client.post(self.url, {'setuju': '1'})
            ctx.assert_not_called()
        self.p.refresh_from_db()
        self.assertEqual(self.p.indikator, '   ')

    def test_ui_disabled_without_login_or_key(self):
        url = reverse('obe:rps_pertemuan', args=[self.mk.pk])
        self.client.logout()
        response = self.client.get(url)
        self.assertContains(response, 'Masuk terlebih dahulu')
        self.assertContains(response, 'type="submit" disabled>Buat rincian')
        self.client.force_login(self.user)
        response = self.client.get(url)
        self.assertContains(response, 'Atur API key Anda')
        self.assertContains(response, 'type="submit" disabled>Buat rincian')
