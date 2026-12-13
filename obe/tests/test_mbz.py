import hashlib
import io
import re
import tarfile
import unittest
from pathlib import Path
from xml.etree import ElementTree as ET

from docx import Document

from obe.services import mbz

JUDUL = ["Pengantar", "Sifat bahan", "Pascapanen", "Pengeringan", "Neraca massa", "Neraca energi", "Pengemasan",
         "UTS", "Mutu & <kualitas>", "Kelayakan", "Studi kasus", "Evaluasi", "Laporan", "Presentasi 1", "Presentasi 2", "UAS"]
SUB = [("SubCPMK-01.1", "Menjelaskan sifat"), ("SubCPMK-01.2", "Menghitung neraca"), ("SubCPMK-02.1", "Mempresentasikan")]
PETA = [0, 0, 0, 0, 1, 1, 1, 1, 1, 1, 2, 2, 2, 2, 2, 2]  # pertemuan 1-8: Sub 0 dan 1; 9-16: Sub 1 dan 2


def contoh(n=16):
    pert = [{"nomor": i + 1, "materi": JUDUL[i], "sub": SUB[PETA[i]]} for i in range(n)]
    cpmk = [{"kode": "CPMK-01", "deskripsi": "Prinsip", "sub": [
                {"kode": k, "deskripsi": d, "materi": [p["materi"] for p in pert if p["sub"][0] == k]} for k, d in SUB[:2]]},
            {"kode": "CPMK-02", "deskripsi": "Analisis", "sub": [
                {"kode": SUB[2][0], "deskripsi": SUB[2][1], "materi": [p["materi"] for p in pert if p["sub"][0] == SUB[2][0]]}]}]
    return {"kode": "TP-201", "nama": "Teknologi Pengolahan", "deskripsi": "Paragraf satu.\nParagraf dua.", "fakultas": "Pertanian",
            "kop": {"kementerian": "KEMENTERIAN X", "universitas": "UNIVERSITAS Y", "alamat": "Jalan Z 1", "kontak": "Email : a@b.id"},
            "cpmk": cpmk, "pertemuan": pert}


class Arsip:
    def __init__(self, isi):
        self.tar = tarfile.open(fileobj=io.BytesIO(isi), mode="r:gz")
        self.nama = self.tar.getnames()

    def bagian(self):
        """Daftar <section> pada indeks cadangan (bukan yang ada di dalam <setting>)."""
        return list(self.xml("moodle_backup.xml").find("information/contents/sections"))

    def baca(self, path):
        return self.tar.extractfile(path).read()

    def xml(self, path):
        return ET.fromstring(self.baca(path))


class TestNomorUjian(unittest.TestCase):
    def test_nomor_ujian(self):
        self.assertEqual(mbz.nomor_ujian(16), (8, 16))
        self.assertEqual(mbz.nomor_ujian(14), (7, 14))
        self.assertEqual(mbz.nomor_ujian(2), (0, 0))


class TestMbz(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.a = Arsip(mbz.buat_mbz(contoh()))

    def test_semua_xml_wellformed(self):
        for n in self.a.nama:
            if n.endswith(".xml"):
                self.a.xml(n)

    def test_tanpa_data_pengguna(self):
        self.assertEqual(len(self.a.xml("users.xml")), 0)
        self.assertEqual(len(self.a.xml("questions.xml")), 0)
        self.assertEqual(len(self.a.xml("course/roles.xml").find("role_assignments")), 0)
        self.assertIsNone(self.a.xml("course/inforef.xml").find("userref"))
        teks = b"".join(self.a.baca(n) for n in self.a.nama if n.endswith(".xml"))
        self.assertNotIn(b"lastip", teks)
        self.assertNotIn(b"@@NULL", teks)

    def test_nama_berkas_aman_untuk_tar(self):
        self.assertTrue(all(len(n) < 100 and not n.startswith("./") for n in self.a.nama))

    def test_bagian_dan_urutan(self):
        akar = self.a.xml("moodle_backup.xml")
        bagian = [(s.findtext("sectionid"), s.findtext("title")) for s in self.a.bagian()]
        self.assertEqual(len(bagian), 17)  # General + 16 pertemuan
        self.assertEqual(bagian[0][1], "0")
        self.assertEqual(bagian[1][1], "1. Pengantar")
        self.assertEqual(bagian[8][1], "8. Ujian Tengah Semester")
        self.assertEqual(bagian[16][1], "16. Ujian Akhir Semester")
        self.assertEqual(bagian[9][1], "9. Mutu & <kualitas>")  # karakter khusus lolos escape

    def test_urutan_modul_sesuai_sequence(self):
        akar = self.a.xml("moodle_backup.xml")
        modul = {m.findtext("moduleid"): m for m in akar.find("information/contents/activities")}
        dipakai = set()
        for s in self.a.bagian():
            sid = s.findtext("sectionid")
            seq = self.a.xml(f"sections/section_{sid}/section.xml").findtext("sequence")
            for mid in filter(None, seq.split(",")):
                self.assertIn(mid, modul)
                self.assertEqual(modul[mid].findtext("sectionid"), sid)
                dipakai.add(mid)
        self.assertEqual(dipakai, set(modul))
        for m in modul.values():
            self.assertIn(m.findtext("directory") + "/module.xml", self.a.nama)

    def test_setelan_tiap_bagian_dan_modul(self):
        nama = [s.findtext("name") for s in self.a.xml("moodle_backup.xml").iter("setting")]
        for m in re.findall(r"activities/(\w+_\d+)/module.xml", " ".join(self.a.nama)):
            self.assertIn(f"{m}_included", nama)
            self.assertIn(f"{m}_userinfo", nama)
        self.assertIn("users", nama)

    def judul_modul(self, sid):
        seq = self.a.xml(f"sections/section_{sid}/section.xml").findtext("sequence").split(",")
        hasil = []
        for mid in seq:
            d = next(n for n in self.a.nama if re.fullmatch(rf"activities/\w+_{mid}/module\.xml", n))
            jenis = d.split("/")[1].split("_")[0]
            hasil.append((jenis, self.a.xml(d.replace("module.xml", f"{jenis}.xml")).find(jenis)))
        return hasil

    def test_general(self):
        isi = self.judul_modul(1000)
        self.assertEqual([(j, e.findtext("name")) for j, e in isi],
                         [("page", "Deskripsi Mata Kuliah"), ("page", "Capaian Pembelajaran"),
                          ("resource", "Rencana Pembelajaran Semester (RPS)"), ("label", "Kontak Dosen")])
        deskripsi = isi[0][1]
        self.assertEqual(deskripsi.findtext("intro"), deskripsi.findtext("content"))  # Page Content = Deskripsi
        self.assertIn("<p>Paragraf dua.</p>", deskripsi.findtext("content"))
        self.assertIn("Silahkan pelajari Rencana Pembelajaran Semester berikut", isi[2][1].findtext("intro"))
        self.assertIn("<strong>Kontak Dosen</strong>", isi[3][1].findtext("intro"))

    def test_halaman_capaian_bersarang(self):
        isi = self.judul_modul(1000)[1][1].findtext("content")
        self.assertIn("<p><strong>CPMK-01</strong> : Prinsip</p>", isi)
        self.assertIn("<li><strong>SubCPMK-01.1</strong> : Menjelaskan sifat<ul><li>Pengantar</li>", isi)
        self.assertLess(isi.index("CPMK-01"), isi.index("SubCPMK-01.1"))
        self.assertLess(isi.index("SubCPMK-01.1"), isi.index("Pengantar"))

    def test_topik_biasa(self):
        isi = self.judul_modul(1001)
        self.assertEqual([(j, e.findtext("name")) for j, e in isi], [("label", "Jurnal Perkuliahan"), ("label", "Pokok Bahasan")])
        jurnal = isi[0][1].findtext("intro")
        for b in ["Nama Pengajar", "Hari/Tanggal", "Waktu", "Metode Perkuliahan", "Kehadiran Mahasiswa"]:
            self.assertIn(b, jurnal)
        self.assertIn("<strong>Pokok Bahasan</strong>", isi[1][1].findtext("intro"))

    def test_topik_ujian(self):
        for sid, jenis, ada, tidak in ((1008, "TENGAH", "SubCPMK-01.1", "SubCPMK-02.1"), (1016, "AKHIR", "SubCPMK-02.1", "SubCPMK-01.1")):
            bagian = self.a.xml(f"sections/section_{sid}/section.xml")
            ringkas = bagian.findtext("summary")
            self.assertIn(f"SOAL UJIAN {jenis} SEMESTER", ringkas)
            self.assertIn("@@PLUGINFILE@@/Logo-UNSOED.png", ringkas)
            self.assertIn("FAKULTAS PERTANIAN", ringkas)
            self.assertIn("Teknologi Pengolahan (TP-201)", ringkas)
            isi = self.judul_modul(sid)
            self.assertEqual([(j, e.findtext("name")) for j, e in isi], [("label", "Keterangan Sub-CPMK")])
            ket = isi[0][1].findtext("intro")
            self.assertIn("Ujian ini dilaksanakan sebagai asesmen untuk", ket)
            self.assertIn(f"{ada}.", ket)
            self.assertNotIn(tidak, ket)

    def test_berkas_dan_hash(self):
        akar = self.a.xml("files.xml")
        berkas = [f for f in akar.iter("file") if f.findtext("filename") != "."]
        self.assertEqual(len(berkas), 3)  # logo di dua topik ujian + RPS kosong
        for f in berkas:
            h = f.findtext("contenthash")
            isi = self.a.baca(f"files/{h[:2]}/{h}")
            self.assertEqual(hashlib.sha1(isi).hexdigest(), h)
            self.assertEqual(len(isi), int(f.findtext("filesize")))
        logo = [f for f in berkas if f.findtext("filename") == "Logo-UNSOED.png"]
        self.assertEqual({f.findtext("itemid") for f in logo}, {"1008", "1016"})
        rps = next(f for f in berkas if f.findtext("filename") == "RPS.docx")
        Document(io.BytesIO(self.a.baca(f"files/{rps.findtext('contenthash')[:2]}/{rps.findtext('contenthash')}")))  # docx valid
        # semua berkas yang dirujuk inforef ada di files.xml
        id_ada = {f.get("id") for f in akar.iter("file")}
        for n in self.a.nama:
            if n.endswith("inforef.xml") and n not in ("course/inforef.xml",):
                for ref in self.a.xml(n).iter("file"):
                    self.assertIn(ref.findtext("id"), id_ada)

    def test_logo_dari_paket(self):
        h = hashlib.sha1((Path(mbz.__file__).parent / "mbz_dasar" / "logo-unsoed.png").read_bytes()).hexdigest()
        self.assertIn(f"files/{h[:2]}/{h}", self.a.nama)

    def test_jumlah_pertemuan_lain(self):
        a = Arsip(mbz.buat_mbz(contoh(14)))
        judul = [s.findtext("title") for s in a.bagian()]
        self.assertEqual(len(judul), 15)
        self.assertEqual(judul[7], "7. Ujian Tengah Semester")
        self.assertEqual(judul[14], "14. Ujian Akhir Semester")


if __name__ == "__main__":
    unittest.main()
