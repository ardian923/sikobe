"""Unit test rumus OBE, memakai angka dari contoh-contoh referensi.

Jalankan dari folder induk paket `obe`:  python -m unittest obe.tests.test_bobot -v
"""
import unittest
from decimal import Decimal as D

from obe.services import bobot as b


def sub(kode, cpmk, cpl, pert, **persen):
    return b.SubCPMK(kode, cpmk, cpl, pert, {k: D(v) for k, v in persen.items()})


class TestBobot(unittest.TestCase):
    def test_bobot_sub_contoh_referensi(self):
        # SKS 2 x pertemuan 3,4,3,2,2 = 6,8,6,4,4 (total 28)
        subs = [sub("S1", "C1", "CPL-01", 3), sub("S2", "C2", "CPL-01", 4), sub("S3", "C3", "CPL-04", 3),
                sub("S4", "C4", "CPL-04", 2), sub("S5", "C5", "CPL-04", 2)]
        hasil = b.bobot_sub_terhadap_mk(subs, sks=2)
        self.assertEqual([b.bulatkan(hasil[k]) for k in ("S1", "S2", "S3", "S4", "S5")],
                         [D("21.43"), D("28.57"), D("21.43"), D("14.29"), D("14.29")])
        self.assertEqual(sum(hasil.values()).quantize(D("0.0000001")), D("100"))

    def test_sks_saling_meniadakan(self):
        subs = [sub("S1", "C1", "CPL-01", 3), sub("S2", "C2", "CPL-01", 5)]
        self.assertEqual(b.bobot_sub_terhadap_mk(subs, 2), b.bobot_sub_terhadap_mk(subs, 4))

    def test_tanpa_pertemuan_error(self):
        with self.assertRaises(ValueError):
            b.bobot_sub_terhadap_mk([sub("S1", "C1", "CPL-01", 0)], 3)

    def test_bobot_cpmk_16_pertemuan(self):
        subs = [sub(f"S{i}", f"C{i}", "CPL-01", 4) for i in range(1, 5)]
        self.assertEqual(set(b.bobot_cpmk_terhadap_mk(subs, 3).values()), {D(25)})

    def test_bobot_cpmk_jumlah_sub(self):
        subs = [sub("S1", "C1", "CPL-01", 3), sub("S2", "C1", "CPL-02", 4), sub("S3", "C2", "CPL-02", 9)]
        hasil = b.bobot_cpmk_terhadap_mk(subs, 3)
        self.assertEqual(hasil["C1"], D(7) / D(16) * 100)

    def test_normalisasi_sub1(self):
        # Sub-CPMK-01 bobot 6/28; proyek 75, tugas 15, UTS 10
        # Sub-CPMK-01 berbobot 21.43 (= 6/28) pada contoh referensi
        subs = [sub("S1", "C1", "CPL-01", 3, proyek=75, tugas=15, uts=10)] + [sub("X", "C9", "CPL-01", 4)] + \
               [sub("Y", "C8", "CPL-01", 3), sub("Z", "C7", "CPL-01", 2), sub("W", "C6", "CPL-01", 2)]
        bobot = b.bobot_sub_terhadap_mk(subs, 2)
        norm = b.normalisasi_asesmen(subs, bobot)
        self.assertEqual(b.bulatkan(norm[("S1", "proyek")]), D("16.07"))
        self.assertEqual(b.bulatkan(norm[("S1", "tugas")]), D("3.21"))
        self.assertEqual(b.bulatkan(norm[("S1", "uts")]), D("2.14"))


class TestNilai(unittest.TestCase):
    def test_nilai_sub_contoh(self):
        persen = {"proyek": D(75), "tugas": D(15), "uts": D(10)}
        self.assertEqual(b.nilai_sub(persen, {"proyek": D(80), "tugas": D(90), "uts": D(70)}), D("80.5"))

    def test_nilai_kosong_dianggap_nol(self):
        persen = {"proyek": D(75), "tugas": D(15), "uts": D(10)}
        self.assertEqual(b.nilai_sub(persen, {"proyek": D(80), "tugas": D(90), "uts": None}), D("73.5"))
        self.assertEqual(b.nilai_sub(persen, {"proyek": D(80), "tugas": D(90)}), D("73.5"))

    def contoh_numerik(self):
        subs = [sub("S1", "C1", "CPL-01", 4), sub("S2", "C2", "CPL-01", 4),
                sub("S3", "C3", "CPL-02", 4), sub("S4", "C4", "CPL-02", 4)]
        nilai = {"S1": D(85), "S2": D(80), "S3": D(90), "S4": D(88)}
        return subs, nilai

    def test_contoh_numerik_referensi(self):
        subs, nilai = self.contoh_numerik()
        self.assertEqual(b.nilai_mk(subs, nilai), D("85.75"))
        self.assertEqual(b.nilai_cpl_dari_mk(subs, nilai, "CPL-01"), D("82.5"))
        self.assertEqual(b.nilai_cpl_dari_mk(subs, nilai, "CPL-02"), D("89"))
        self.assertEqual(b.nilai_cpmk(subs, nilai, "C3"), D(90))

    def test_invarian_nilai_mk_sama_dengan_rata_cpl(self):
        # Tiap Sub-CPMK mendukung tepat satu CPL, jadi rata-rata CPL berbobot porsi pertemuan = nilai MK
        subs, nilai = self.contoh_numerik()
        porsi = {"CPL-01": D(8), "CPL-02": D(8)}
        total = sum(porsi.values())
        rata = sum(b.nilai_cpl_dari_mk(subs, nilai, c) * p for c, p in porsi.items()) / total
        self.assertEqual(rata, b.nilai_mk(subs, nilai))

    def test_cpl_tanpa_sub_cpmk_adalah_none(self):
        subs, nilai = self.contoh_numerik()
        self.assertIsNone(b.nilai_cpl_dari_mk(subs, nilai, "CPL-03"))

    def test_nilai_akhir_cpl_lintas_mk(self):
        # MK A 3 SKS: sub (3,3 pertemuan) nilai 80 dan 60 -> 70; MK B 2 SKS -> 90
        subs_a = [sub("A1", "C1", "CPL-01", 3), sub("A2", "C2", "CPL-01", 3)]
        nilai_a = b.nilai_cpl_dari_mk(subs_a, {"A1": D(80), "A2": D(60)}, "CPL-01")
        self.assertEqual(nilai_a, D(70))
        self.assertEqual(b.nilai_akhir_cpl([(3, nilai_a), (2, D(90))]), D(78))


class TestProgres(unittest.TestCase):
    def test_progres_contoh(self):
        hasil = b.progres_cpl(10, [(3, D(80)), (2, D(70))])
        self.assertEqual(hasil["cakupan"], D(50))
        self.assertEqual(hasil["nilai_sementara"], D(76))
        self.assertEqual(hasil["terakumulasi"], D(38))

    def test_terakumulasi_sama_dengan_nilai_akhir_saat_penuh(self):
        data = [(3, D(70)), (2, D(90))]
        self.assertEqual(b.progres_cpl(5, data)["terakumulasi"], b.nilai_akhir_cpl(data))

    def test_belum_ditempuh(self):
        hasil = b.progres_cpl(10, [])
        self.assertEqual((hasil["cakupan"], hasil["terakumulasi"]), (D(0), D(0)))
        self.assertIsNone(hasil["nilai_sementara"])
        self.assertEqual(b.status_cpl(None, D(0)), "belum_ditempuh")

    def test_status_dengan_ambang_56(self):
        self.assertEqual(b.status_cpl(D(80), D(100)), "tercapai")
        self.assertEqual(b.status_cpl(D(70), D(75)), "berjalan")
        self.assertEqual(b.status_cpl(D(52), D(25)), "di_bawah_ambang")
        self.assertEqual(b.status_cpl(D(56), D(100)), "tercapai")  # tepat di ambang dianggap tercapai


class TestLainnya(unittest.TestCase):
    def test_validasi_persen(self):
        self.assertEqual(b.validasi_persen({"proyek": D(75), "tugas": D(15), "uts": D(10)}), [])
        self.assertTrue(b.validasi_persen({"proyek": D(80), "tugas": D(10)}))   # total 90
        self.assertTrue(b.validasi_persen({}))                                   # minimal 1 jenis
        self.assertTrue(b.validasi_persen({"proyek": D(100), "lisan": D(0)}))    # jenis tak dikenal

    def test_nilai_terakhir_untuk_mk_diulang(self):
        data = [("MK1", "20231", 50), ("MK1", "20241", 70), ("MK2", "20232", 80)]
        hasil = b.terakhir_per_kunci(data, kunci=lambda x: x[0], periode=lambda x: x[1])
        self.assertEqual(hasil["MK1"][2], 70)
        self.assertEqual(hasil["MK2"][2], 80)

    def test_persen_tercapai(self):
        lulus, peserta, persen = b.persen_tercapai([D(60), D(56), D(55)])
        self.assertEqual((lulus, peserta), (2, 3))
        self.assertEqual(b.bulatkan(persen), D("66.67"))
        self.assertIsNone(b.persen_tercapai([]))


if __name__ == "__main__":
    unittest.main()
