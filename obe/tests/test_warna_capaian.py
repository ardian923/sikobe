from django.urls import reverse
from obe.tests.test_hitung import Dasar

class TestWarnaCapaian(Dasar):
    def test_belum_terdaftar_memakai_warna_peringatan_di_diagnosis(self):
        mk, a = self.buat_mk('TERDAFTAR', 2, [('CPL-01', 1)])
        self.buat_mk('BELUM', 2, [('CPL-01', 1)])
        self.ikut(mk, '20231', a, [70])
        resp = self.client.get(reverse('obe:capaian_diagnosis', args=[self.kur.pk]), {'nim': self.mhs.nim, 'cpl':'CPL-01'})
        self.assertContains(resp, '<span class="text-warning">(belum terdaftar)</span>', html=True)
