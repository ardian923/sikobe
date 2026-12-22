from io import BytesIO
from docx import Document
from django.urls import reverse
from obe.services.portofolio import nilai_huruf
from obe.tests.test_hitung import Dasar

class TestPortofolio(Dasar):
    def test_nilai_huruf(self):
        for n,h in [('80','A'),('75','AB'),('70','B'),('65','BC'),('60','C'),('56','CD'),('46','D'),('45.99','E')]:
            self.assertEqual(nilai_huruf(n), h)

    def test_unduh_kelas(self):
        mk, ases = self.buat_mk('MK01', 3, [('CPL-01',2)])
        kelas,_ = self.ikut(mk,'20231',ases,[80])
        page=self.client.get(reverse('obe:rps_hasil',args=[mk.pk]), {'rps': kelas.rps_id})
        self.assertContains(page,'Unduh Portofolio')
        r=self.client.get(reverse('obe:portofolio_unduh',args=[mk.pk]), {'kelas':kelas.pk, 'rps':kelas.rps_id})
        self.assertEqual(r.status_code,200)
        d=Document(BytesIO(r.content))
        self.assertIn('MK01',d.paragraphs[1].text)
        self.assertIn('Teknik Pertanian',d.paragraphs[2].text)
        self.assertNotIn('DE',[c.text for c in d.tables[3].rows[0].cells])
        self.assertEqual(d.tables[1].rows[1].cells[-1].text,'A')
        self.assertNotIn('Nama', [c.text for c in d.tables[1].rows[0].cells])
        self.assertEqual([s.orientation for s in d.sections], [0, 1, 0])
        self.assertIn('75%', ' '.join(p.text for p in d.paragraphs))

    def test_portofolio_menunjukkan_alasan_ketika_belum_ada_pertemuan(self):
        mk, ases = self.buat_mk('MK02', 3, [('CPL-01', 0)])
        kelas, _ = self.ikut(mk, '20231', ases, [80])
        page = self.client.get(reverse('obe:rps_hasil', args=[mk.pk]), {'rps': kelas.rps_id})
        self.assertContains(page, 'Unduh Portofolio')
        self.assertContains(page, 'portofolio dapat diunduh')
        self.assertContains(page, 'disabled')

    def test_portofolio_mengikuti_periode_dan_kelas_terpilih(self):
        mk, ases = self.buat_mk('MK03', 3, [('CPL-01', 2)])
        kelas_lama, _ = self.ikut(mk, '20231', ases, [80])
        kelas_baru, _ = self.ikut(mk, '20232', ases, [70])
        url = reverse('obe:rps_hasil', args=[mk.pk])
        self.client.get(url, {'rps': kelas_baru.rps_id})
        page = self.client.get(url, {'rps': kelas_lama.rps_id})
        link = reverse('obe:portofolio_unduh', args=[mk.pk])
        self.assertContains(page, f'{link}?kelas={kelas_lama.pk}&amp;rps={kelas_lama.rps_id}')
        self.assertNotContains(page, f'{link}?kelas={kelas_baru.pk}')
        self.assertEqual(self.client.get(link, {'kelas': kelas_lama.pk}).status_code, 200)
