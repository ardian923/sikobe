import unittest
from io import BytesIO

from openpyxl import Workbook

from obe.services import excel


class TestExcel(unittest.TestCase):
    def test_bolak_balik(self):
        data = [("TP-201", "Teknologi Pengolahan", 3, "Wajib", {"CPL-01", "CPL-03"}),
                ("TPT-1", "Fisika", 2, "Pilihan", set())]
        isi = excel.buat_template(["CPL-01", "CPL-02", "CPL-03"], data)
        baris, galat = excel.baca_template(BytesIO(isi), ["CPL-01", "CPL-02", "CPL-03"])
        self.assertEqual(galat, [])
        self.assertEqual(baris[0], {"kode": "TP-201", "nama": "Teknologi Pengolahan", "sks": 3, "jenis": "W",
                                    "cpl": {"CPL-01", "CPL-03"}})
        self.assertEqual((baris[1]["jenis"], baris[1]["cpl"]), ("P", set()))

    def buat(self, judul, *baris):
        wb = Workbook()
        ws = wb.active
        ws.append(judul)
        for b in baris:
            ws.append(list(b))
        buf = BytesIO()
        wb.save(buf)
        buf.seek(0)
        return buf

    def test_validasi(self):
        j = excel.KOLOM_TETAP + ["CPL-01"]
        _, galat = excel.baca_template(self.buat(j, ("A", "Satu", 0, "Wajib", "x"), ("", "Tanpa kode", 2, "", ""),
                                                 ("B", "Dua", 2, "Lisan", ""), ("C", "Tiga", 2, "", ""),
                                                 ("C", "Tiga lagi", 2, "", "")), ["CPL-01"])
        teks = " | ".join(galat)
        self.assertIn("Baris 2: SKS", teks)
        self.assertIn("Baris 3: kode dan nama", teks)
        self.assertIn("Baris 4: jenis", teks)
        self.assertIn("lebih dari sekali", teks)

    def test_kolom_cpl_asing_dan_judul_salah(self):
        _, galat = excel.baca_template(self.buat(excel.KOLOM_TETAP + ["CPL-09"], ("A", "Satu", 2, "", "x")), ["CPL-01"])
        self.assertIn("CPL-09", galat[0])
        _, galat = excel.baca_template(self.buat(["Kode", "Nama"]), ["CPL-01"])
        self.assertIn("Judul kolom", galat[0])
        _, galat = excel.baca_template(BytesIO(b"bukan excel"), ["CPL-01"])
        self.assertIn("tidak dapat dibaca", galat[0])


if __name__ == "__main__":
    unittest.main()
