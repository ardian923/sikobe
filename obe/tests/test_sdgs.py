import unittest

from obe.services.sdgs import SDGS_DATA, nomor_sdgs


class TestSDGs(unittest.TestCase):
    def test_data_awal(self):
        self.assertEqual(len(SDGS_DATA), 16)
        self.assertEqual([k for k, _ in SDGS_DATA], [f"SDGs {i:02d}" for i in range(1, 17)])
        self.assertTrue(all(d.strip() for _, d in SDGS_DATA))

    def test_nomor(self):
        self.assertEqual(nomor_sdgs("SDGs 02"), 2)
        self.assertEqual(nomor_sdgs("SDGs 16"), 16)
        self.assertEqual(nomor_sdgs("Lainnya"), "Lainnya")


if __name__ == "__main__":
    unittest.main()
