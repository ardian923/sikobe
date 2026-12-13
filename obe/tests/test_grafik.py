import unittest

from obe.services.grafik import grafik_garis, label_sebaran


class TestGrafik(unittest.TestCase):
    def test_label_sebaran(self):
        self.assertEqual(label_sebaran([56, 70, 85]), ["< 56", "56–69", "70–84", "≥ 85"])

    def test_grafik(self):
        svg = grafik_garis(["20231", "20232", "20241"], {"CPL-01": [78, 76, 80], "CPL-02": [None, 64, 70], "CPL-04": [None, None, 52]}, 56)
        self.assertTrue(svg.startswith("<svg") and svg.endswith("</svg>"))
        self.assertEqual(svg.count("<polyline"), 2)          # CPL-04 hanya satu titik
        self.assertIn("Ambang 56", svg)
        self.assertIn("20232", svg)
        self.assertEqual(svg.count("<circle"), 3 + 2 + 1)

    def test_satu_periode_dan_escape(self):
        svg = grafik_garis(["<x>"], {"A&B": [60]}, 56)
        self.assertIn("&lt;x&gt;", svg)
        self.assertIn("A&amp;B", svg)


if __name__ == "__main__":
    unittest.main()
