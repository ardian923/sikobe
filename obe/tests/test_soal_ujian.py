from io import BytesIO
from decimal import Decimal
from docx import Document
from django.urls import reverse
from obe.models import Asesmen
from obe.tests.test_hitung import Dasar

class TestSoalUjian(Dasar):
    def test_halaman_dan_unduhan(self):
        mk, ases = self.buat_mk('UJ01', 2, [('CPL-01', 2), ('CPL-02', 2)])
        Asesmen.objects.create(sub_cpmk=ases[0].sub_cpmk, jenis='uts', persen_dalam_sub=30)
        Asesmen.objects.create(sub_cpmk=ases[1].sub_cpmk, jenis='uas', persen_dalam_sub=20)
        url=reverse('obe:rps_soal',args=[mk.pk])
        r=self.client.get(url,{'jenis':'uts','periode':'20232','jumlah':2,'skor':1})
        self.assertContains(r,'C1-S1'); self.assertNotContains(r,'C2-S2'); self.assertContains(r,'Kemampuan yang diujikan')
        r=self.client.get(url,{'jenis':'uts','periode':'20232','jumlah':2,'skor':1,'unduh':1})
        self.assertEqual(r.status_code,200); d=Document(BytesIO(r.content)); text=' '.join(p.text for p in d.paragraphs)
        self.assertIn('20232',text); self.assertIn('Soal 2',text); self.assertNotIn('Skor:',text)
        self.assertEqual([c.text for c in d.tables[0].rows[0].cells], ['Sub-CPMK','CPL','Kemampuan yang diujikan'])
        r=self.client.get(url,{'jenis':'uas','jumlah':1,'skor':0,'unduh':1}); d=Document(BytesIO(r.content))
        self.assertNotIn('Skor:', ' '.join(p.text for p in d.paragraphs)); self.assertEqual(d.tables[0].rows[1].cells[0].text,'C2-S2')

    def test_input_dan_tanpa_pertemuan(self):
        mk,_=self.buat_mk('UJ02',2,[('CPL-01',0)])
        url=reverse('obe:rps_soal',args=[mk.pk])
        self.assertContains(self.client.get(url),'Petakan pertemuan')
        for q in ({'unduh':1},{'jumlah':0},{'jenis':'lain'}): self.assertEqual(self.client.get(url,q).status_code,400)

    def test_setiap_sub_mendapat_soal(self):
        mk, ases = self.buat_mk('UJ03', 2, [('CPL-01', 1), ('CPL-02', 1)])
        for a in ases: Asesmen.objects.create(sub_cpmk=a.sub_cpmk, jenis='uts', persen_dalam_sub=50)
        r=self.client.get(reverse('obe:rps_soal',args=[mk.pk]), {'jenis':'uts','jumlah':2,'unduh':1})
        d=Document(BytesIO(r.content)); paragraphs=[p.text for p in d.paragraphs]
        self.assertEqual(paragraphs.count('Soal 1'),2)
        self.assertEqual(paragraphs.count('Soal 2'),2)
        self.assertLess(paragraphs.index('C1-S1'),paragraphs.index('C2-S2'))
