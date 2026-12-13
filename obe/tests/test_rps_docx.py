import unittest
from decimal import Decimal as D
from io import BytesIO

from docx import Document
from docx.enum.section import WD_ORIENT

from obe.services import rps_docx as r


def contoh(jumlah=3):
    return {
        "kementerian": "Kementerian Pendidikan Tinggi, Sains, dan Teknologi", "universitas": "Universitas Contoh",
        "prodi": "Teknik Pertanian", "jenis": "Wajib", "kode": "TP-201", "nama": "Teknologi Pengolahan", "dosen": "",
        "cpl": [("CPL-01", "Deskripsi satu", True), ("CPL-02", "Deskripsi dua", False)],
        "deskripsi_mk": "Mata kuliah ini membahas dasar pengolahan.",
        "cpmk": [{"kode": "CPMK-01", "deskripsi": "Menjelaskan prinsip",
                  "sub": [{"kode": "SubCPMK-01.1", "deskripsi": "Sifat bahan"}, {"kode": "SubCPMK-01.2", "deskripsi": "Neraca massa"}]}],
        "matriks": {"cpl": ["CPL-01", "CPL-02"], "baris": [
            {"kode": "CPMK-01", "level": 0, "centang": {"CPL-01", "CPL-02"}},
            {"kode": "SubCPMK-01.1", "level": 1, "centang": {"CPL-01"}},
            {"kode": "SubCPMK-01.2", "level": 1, "centang": {"CPL-02"}}]},
        "penilaian": {"sub": ["SubCPMK-01.1", "SubCPMK-01.2"], "baris": [("Tugas", [D(40), D(30)]), ("UAS", [D(60), D(70)])]},
        "mingguan": [{"pekan": i, "sub": "CPMK-01-SubCPMK-01.1", "teknik": "Kuis mengenai: X", "materi": f"Materi {i}"}
                     for i in range(1, jumlah + 1)],
    }


def teks_tabel(doc):
    return [[[c.text for c in row.cells] for row in t.rows] for t in doc.tables]


class TestTeks(unittest.TestCase):
    def test_gabung_nama(self):
        self.assertEqual(r.gabung_nama(["Kuis"]), "Kuis")
        self.assertEqual(r.gabung_nama(["Kuis", "Tugas"]), "Kuis dan Tugas")
        self.assertEqual(r.gabung_nama(["A", "B", "C"]), "A, B dan C")

    def test_teknik_penilaian(self):
        self.assertEqual(r.teknik_penilaian(["quiz", "tugas"], "Neraca massa"), "Tugas dan Kuis mengenai: Neraca massa")
        self.assertEqual(r.teknik_penilaian(["uts"], " "), "UTS")
        self.assertEqual(r.teknik_penilaian([], "Materi"), "")


class TestDokumen(unittest.TestCase):
    def setUp(self):
        self.doc = Document(BytesIO(r.buat_rps(contoh())))

    def test_landscape_a4(self):
        sec = self.doc.sections[0]
        self.assertEqual(sec.orientation, WD_ORIENT.LANDSCAPE)
        self.assertGreater(sec.page_width, sec.page_height)

    def test_kop_dan_judul(self):
        teks = "\n".join(p.text for p in self.doc.paragraphs)
        for s in ["KEMENTERIAN PENDIDIKAN TINGGI, SAINS, DAN TEKNOLOGI", "UNIVERSITAS CONTOH", "PROGRAM STUDI TEKNIK PERTANIAN",
                  "CAPAIAN PEMBELAJARAN", "KOMPONEN PENILAIAN", "RENCANA PEMBELAJARAN MINGGUAN", "REFERENSI UTAMA", "CONTOH SOAL",
                  "Mata kuliah ini membahas dasar pengolahan."]:
            self.assertIn(s, teks)

    def test_urutan_capaian_dan_tabel_cpl(self):
        judul = [p.text for p in self.doc.paragraphs]
        self.assertLess(judul.index("Deskripsi Mata Kuliah"), judul.index("Capaian Pembelajaran Lulusan (CPL) Program Studi"))
        cpl = teks_tabel(self.doc)[2]
        self.assertEqual(cpl[0], ["CPL", "Deskripsi", "Didukung mata kuliah ini"])
        self.assertEqual((cpl[1][0], cpl[1][2], cpl[2][0], cpl[2][2]), ("CPL-01", "√", "CPL-02", ""))

    def test_sdgs_setelah_deskripsi_dan_dihilangkan_bila_kosong(self):
        d = contoh()
        d["sdgs"] = [(2, "Mengakhiri kelaparan"), (13, "Mengatasi perubahan iklim")]
        doc = Document(BytesIO(r.buat_rps(d)))
        judul = [p.text for p in doc.paragraphs]
        i = judul.index("Sustainable Development Goals (SDGs) yang Didukung")
        self.assertEqual(judul.index("Deskripsi Mata Kuliah") + 1 < i, True)
        self.assertLess(i, judul.index("Capaian Pembelajaran Lulusan (CPL) Program Studi"))
        sdgs = teks_tabel(doc)[2]
        self.assertEqual(sdgs, [["No", "Deskripsi SDGs"], ["2", "Mengakhiri kelaparan"], ["13", "Mengatasi perubahan iklim"]])
        for kosong in ([], None):
            d["sdgs"] = kosong
            doc = Document(BytesIO(r.buat_rps(d)))
            self.assertNotIn("Sustainable Development Goals (SDGs) yang Didukung", [p.text for p in doc.paragraphs])

    def test_identitas_dan_pengesahan(self):
        identitas, pengesahan = teks_tabel(self.doc)[:2]
        self.assertEqual(identitas[0][0], "IDENTITAS MATA KULIAH")
        self.assertEqual([b[1] for b in identitas[1:]], ["Teknik Pertanian", "Wajib", "TP-201 / Teknologi Pengolahan", ""])
        self.assertEqual(pengesahan[0], ["Koordinator Mata Kuliah", "Gugus Kendali Mutu Program Studi", "Ketua Program Studi"])
        self.assertTrue(all(c.startswith("(") and c.endswith(")") for c in pengesahan[2]))

    def test_matriks_dan_penilaian(self):
        t = teks_tabel(self.doc)
        matriks, penilaian = t[3], t[4]
        self.assertEqual(matriks[1][1:], ["CPL-01", "CPL-02"])
        self.assertEqual(matriks[2][1:], ["√", "√"])      # CPMK-01 melayani dua CPL
        self.assertEqual(matriks[3][1:], ["√", ""])       # SubCPMK-01.1
        self.assertEqual(penilaian[-1], ["Total", "100", "100"])

    def test_mingguan(self):
        mingguan = teks_tabel(self.doc)[5]
        self.assertEqual(len(mingguan), 2 + 3)            # dua baris judul + tiga pekan
        self.assertEqual(mingguan[2][0], "1")
        self.assertIn("Kuis mengenai: X", mingguan[2])
        self.assertEqual(mingguan[2][6], "Materi 1")

    def test_banyak_pekan(self):
        doc = Document(BytesIO(r.buat_rps(contoh(16))))
        self.assertEqual(len(doc.tables[5].rows), 18)


if __name__ == "__main__":
    unittest.main()
