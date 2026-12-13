from decimal import Decimal as D
from django.urls import reverse
from obe.models import MataKuliah, RencanaCPLMK
from obe.services import hitung
from obe.tests.test_hitung import Dasar

class TestCakupanWajib(Dasar):
    def test_wajib_pilihan_dan_diagnosis(self):
        a,ases=self.buat_mk('A',3,[('CPL-01',1)])
        self.buat_mk('B',1,[('CPL-01',1)])
        p,_=self.buat_mk('P',2,[('CPL-01',1)]);p.jenis=MataKuliah.Jenis.PILIHAN;p.save()
        self.ikut(a,'20231',ases,[80])
        r=hitung.capaian_mahasiswa(self.mhs,self.kur)[0]
        self.assertEqual(r['cakupan_wajib'],D(75));self.assertTrue(r['ada_pilihan'])
        page=self.client.get(reverse('obe:capaian',args=[self.kur.pk]),{'nim':self.mhs.nim})
        self.assertContains(page,'75%*');self.assertNotContains(page,'(belum terdaftar)')
        page=self.client.get(reverse('obe:capaian_diagnosis',args=[self.kur.pk]),{'nim':self.mhs.nim,'cpl':'CPL-01'})
        self.assertContains(page,'<span class="text-warning">(belum terdaftar)</span>',html=True)
    def test_hanya_pilihan_dan_tanpa_pendukung(self):
        p,ases=self.buat_mk('P',3,[('CPL-01',1)]);p.jenis='P';p.save();self.ikut(p,'20231',ases,[80])
        r=hitung.capaian_mahasiswa(self.mhs,self.kur)
        self.assertIsNone(r[0]['cakupan_wajib']);self.assertTrue(r[0]['ada_pilihan']);self.assertEqual(r[0]['status'],'berjalan')
        self.assertIsNone(r[1]['cakupan_wajib']);self.assertFalse(r[1]['ada_pilihan'])
        page=self.client.get(reverse('obe:capaian',args=[self.kur.pk]),{'nim':self.mhs.nim});self.assertContains(page,'–*')
