import unittest
from decimal import Decimal as D
from io import BytesIO

from openpyxl import load_workbook

from obe.services import excel_nilai as xn

LABEL = ["C1/S1 · Tugas", "C1/S1 · UTS"]
IDS = [11, 12]


def buat(peserta=()):
    return xn.buat_template(LABEL, IDS, 5, "abc", peserta)


def ubah(isi, fungsi):
    wb = load_workbook(BytesIO(isi))
    fungsi(wb)
    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf


class TestExcelNilai(unittest.TestCase):
    def baca(self, berkas, kelas=5, versi="abc"):
        return xn.baca_template(berkas, kelas, versi, IDS, LABEL)

    def test_bolak_balik_dan_sel_kosong(self):
        isi = buat([("2201001", "Ahmad", [D(85), None]), ("2201002", "Bella", [D("72.5"), D(60)])])
        baris, galat, peringatan = self.baca(BytesIO(isi))
        self.assertEqual(galat, [])
        self.assertEqual(baris[0]["skor"], {11: D(85), 12: None})
        self.assertEqual(baris[1]["skor"], {11: D("72.5"), 12: D(60)})
        self.assertEqual(len(peringatan), 1)
        self.assertIn("1 sel kosong dianggap 0", peringatan[0])

    def test_baris_baru_koma_desimal_dan_nim_angka(self):
        def tambah(wb):
            wb["Nilai"].append([2201003, "Citra", "88,5", 90])
        baris, galat, _ = self.baca(ubah(buat(), tambah))
        self.assertEqual(galat, [])
        self.assertEqual((baris[0]["nim"], baris[0]["skor"][11]), ("2201003", D("88.5")))

    def test_galat_isian(self):
        def tambah(wb):
            ws = wb["Nilai"]
            ws.append(["1", "A", "abc", 120])
            ws.append(["1", "B", 10, 10])
            ws.append([None, "Tanpa NIM", 10, 10])
        _, galat, _ = self.baca(ubah(buat(), tambah))
        teks = " | ".join(galat)
        self.assertIn("bukan angka", teks)
        self.assertIn("0 sampai 100", teks)
        self.assertIn("lebih dari sekali", teks)
        self.assertIn("NIM wajib", teks)

    def test_verifikasi_template(self):
        isi = buat()
        self.assertIn("kelas lain", self.baca(BytesIO(isi), kelas=6)[1][0])
        self.assertIn("sudah berubah", self.baca(BytesIO(isi), versi="xyz")[1][0])
        self.assertIn("tidak dikenali", self.baca(ubah(isi, lambda wb: wb.remove(wb["_meta"])))[1][0])
        self.assertIn("Judul kolom", self.baca(ubah(isi, lambda wb: wb["Nilai"].__setitem__("C1", "ubah")))[1][0])
        self.assertIn("tidak dapat dibaca", self.baca(BytesIO(b"x"))[1][0])


if __name__ == "__main__":
    unittest.main()
