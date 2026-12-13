import unittest

from obe.services.angkatan import tahun_angkatan


class TestAngkatan(unittest.TestCase):
    def test_contoh(self):
        self.assertEqual(tahun_angkatan("A1C024010"), 2024)
        self.assertEqual(tahun_angkatan("A1C018005"), 2018)
        self.assertEqual(tahun_angkatan(" a1c023011 "), 2023)

    def test_tak_terbaca(self):
        for nim in (None, "", "A1C0", "A1CXY4010", "A1C0 4010", "A1C0-4"):
            self.assertIsNone(tahun_angkatan(nim), nim)


if __name__ == "__main__":
    unittest.main()
