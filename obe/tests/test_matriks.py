import unittest
from decimal import Decimal as D

from obe.services import matriks


class TestMatriks(unittest.TestCase):
    def test_valid_dan_koma_desimal(self):
        bersih, galat = matriks.baca_matriks({"p_1_proyek": "75", "p_1_tugas": "12,5", "p_1_uts": "12.5", "p_1_quiz": ""}, ["1"])
        self.assertEqual(galat, {})
        self.assertEqual(bersih["1"], {"proyek": D(75), "tugas": D("12.5"), "uts": D("12.5")})

    def test_total_bukan_100(self):
        _, galat = matriks.baca_matriks({"p_1_proyek": "60", "p_1_tugas": "30"}, ["1"])
        self.assertIn("harus 100", galat["1"][0])

    def test_kolom_kosong_diperbolehkan_sebagai_draf(self):
        bersih, galat = matriks.baca_matriks({"p_2_uas": "100"}, ["1", "2"])
        self.assertEqual((bersih["1"], galat), ({}, {}))

    def test_bukan_angka_dan_di_luar_rentang(self):
        _, galat = matriks.baca_matriks({"p_1_proyek": "abc", "p_1_tugas": "120", "p_1_uts": "NaN"}, ["1"])
        teks = " ".join(galat["1"])
        self.assertIn("proyek bukan angka", teks)
        self.assertIn("tugas harus antara", teks)
        self.assertIn("uts bukan angka", teks)

    def test_nol_dianggap_tidak_dipakai(self):
        bersih, galat = matriks.baca_matriks({"p_1_proyek": "100", "p_1_tugas": "0"}, ["1"])
        self.assertEqual((bersih["1"], galat), ({"proyek": D(100)}, {}))


if __name__ == "__main__":
    unittest.main()
