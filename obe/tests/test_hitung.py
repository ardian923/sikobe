"""Test penghubung ORM <-> rumus (butuh Django). Jalankan: python manage.py test obe"""
from decimal import Decimal as D

from django.test import TestCase

from obe.models import (CPL, CPMK, Asesmen, Kelas, Kurikulum, Mahasiswa, MataKuliah, Nilai, Pendaftaran,
                        Pertemuan, Prodi, RencanaCPLMK, SubCPMK, Periode, RPS)
from obe.services import bobot, hitung


class Dasar(TestCase):
    def setUp(self):
        self.prodi = Prodi.objects.create(kode="TP", nama="Teknik Pertanian")
        self.kur = Kurikulum.objects.create(prodi=self.prodi, tahun_mulai=2023)
        self.cpl = {k: CPL.objects.create(kurikulum=self.kur, kode=k, deskripsi=k) for k in ("CPL-01", "CPL-02")}
        self.mhs = Mahasiswa.objects.create(nim="1", nama="A", prodi=self.prodi)

    def buat_mk(self, kode, sks, subs):
        """subs = [(kode CPL, jumlah pertemuan), ...]. Tiap Sub-CPMK punya CPMK sendiri dan satu asesmen
        'tugas' 100%. Mengembalikan (mata kuliah, daftar asesmen sesuai urutan subs)."""
        mk = MataKuliah.objects.create(kurikulum=self.kur, kode=kode, nama=kode, sks=sks)
        periode, _ = Periode.objects.get_or_create(kurikulum=self.kur, kode="20231")
        rps = RPS.objects.create(mata_kuliah=mk, periode=periode)
        nomor, asesmen = 0, []
        for i, (c, n) in enumerate(subs, 1):
            RencanaCPLMK.objects.get_or_create(cpl=self.cpl[c], mata_kuliah=mk)
            cpmk = CPMK.objects.create(rps=rps, kode=f"C{i}", deskripsi="-")
            sub = SubCPMK.objects.create(cpmk=cpmk, cpl=self.cpl[c], kode=f"S{i}", deskripsi="-")
            asesmen.append(Asesmen.objects.create(sub_cpmk=sub, jenis="tugas", persen_dalam_sub=100))
            for _ in range(n):
                nomor += 1
                Pertemuan.objects.create(rps=rps, nomor=nomor, sub_cpmk=sub)
        return mk, asesmen

    def ikut(self, mk, periode, asesmen, skor, mahasiswa=None):
        periode_obj, _ = Periode.objects.get_or_create(kurikulum=self.kur, kode=periode)
        rps = mk.rps.first()
        if rps.periode_id != periode_obj.pk:
            sumber = rps
            rps, dibuat = RPS.objects.get_or_create(mata_kuliah=mk, periode=periode_obj)
            if dibuat:
                from obe.views import _salin_rps
                _salin_rps(sumber, rps)
        kelas = Kelas.objects.create(rps=rps)
        p = Pendaftaran.objects.create(mahasiswa=mahasiswa or self.mhs, kelas=kelas)
        for a, s in zip(asesmen, skor):
            a = Asesmen.objects.get(sub_cpmk__cpmk__rps=rps, sub_cpmk__cpmk__kode=a.sub_cpmk.cpmk.kode, sub_cpmk__kode=a.sub_cpmk.kode, jenis=a.jenis)
            Nilai.objects.create(pendaftaran=p, asesmen=a, skor=D(s))
        return kelas, p


class TestHitung(Dasar):
    def test_bobot_contoh_referensi(self):
        mk, _ = self.buat_mk("MK", 2, [("CPL-01", 3), ("CPL-01", 4), ("CPL-02", 3), ("CPL-02", 2), ("CPL-02", 2)])
        r = hitung.hitung_bobot(mk)
        self.assertEqual([bobot.bulatkan(r.bobot_sub[s.kode]) for s in r.subs],
                         [D("21.43"), D("28.57"), D("21.43"), D("14.29"), D("14.29")])

    def test_contoh_numerik_referensi(self):
        mk, ases = self.buat_mk("MK", 3, [("CPL-01", 4), ("CPL-01", 4), ("CPL-02", 4), ("CPL-02", 4)])
        kelas, _ = self.ikut(mk, "20232", ases, [85, 80, 90, 88])
        h = hitung.hitung_kelas(kelas)[0]
        self.assertEqual(h.nilai_mk, D("85.75"))
        self.assertEqual(h.nilai_cpl["CPL-01"], D("82.5"))
        self.assertEqual(h.nilai_cpl["CPL-02"], D("89"))

    def test_tanpa_pertemuan_error(self):
        mk, ases = self.buat_mk("MK", 3, [("CPL-01", 0)])
        kelas, _ = self.ikut(mk, "20232", ases, [80])
        with self.assertRaises(ValueError):
            hitung.hitung_kelas(kelas)

    def test_capaian_mahasiswa_lintas_mk(self):
        mk_a, a = self.buat_mk("A", 3, [("CPL-01", 3), ("CPL-01", 3)])
        mk_b, b_ = self.buat_mk("B", 2, [("CPL-01", 4)])
        self.ikut(mk_a, "20231", a, [80, 60])
        self.ikut(mk_b, "20232", b_, [90])
        baris = {r["cpl"]: r for r in hitung.capaian_mahasiswa(self.mhs, self.kur)}
        self.assertEqual((baris["CPL-01"]["cakupan"], baris["CPL-01"]["terakumulasi"]), (D(100), D(78)))
        self.assertEqual(baris["CPL-01"]["status"], "tercapai")
        self.assertEqual(baris["CPL-02"]["status"], "belum_ditempuh")
        # sampai semester pertama saja: baru MK A (3 dari 5 SKS)
        awal = {r["cpl"]: r for r in hitung.capaian_mahasiswa(self.mhs, self.kur, "20231")}["CPL-01"]
        self.assertEqual((awal["cakupan"], awal["nilai_sementara"], awal["terakumulasi"]), (D(60), D(70), D(42)))
        self.assertEqual(awal["status"], "berjalan")

    def test_mk_diulang_memakai_nilai_terakhir(self):
        mk, a = self.buat_mk("B", 2, [("CPL-01", 4)])
        self.ikut(mk, "20231", a, [50])
        self.ikut(mk, "20241", a, [90])
        baris = {r["cpl"]: r for r in hitung.capaian_mahasiswa(self.mhs, self.kur)}
        self.assertEqual(baris["CPL-01"]["nilai_sementara"], D(90))

    def test_capaian_kelas(self):
        mk, a = self.buat_mk("K", 2, [("CPL-01", 4)])
        kelas, _ = self.ikut(mk, "20232", a, [80])
        m2 = Mahasiswa.objects.create(nim="2", nama="B", prodi=self.prodi)
        self.ikut_ke_kelas = Pendaftaran.objects.create(mahasiswa=m2, kelas=kelas)
        asesmen_kelas = Asesmen.objects.get(sub_cpmk__cpmk__rps=kelas.rps, sub_cpmk__kode=a[0].sub_cpmk.kode, jenis=a[0].jenis)
        Nilai.objects.create(pendaftaran=self.ikut_ke_kelas, asesmen=asesmen_kelas, skor=D(40))
        hasil = hitung.capaian_kelas(kelas)
        self.assertEqual(hasil["peserta"], 2)
        self.assertEqual(hasil["cpl"]["CPL-01"]["rata"], D(60))
        self.assertEqual(hasil["cpl"]["CPL-01"]["tercapai"][:2], (1, 2))  # ambang 56: hanya yang 80

    def test_masalah_rps(self):
        mk, _ = self.buat_mk("MK", 3, [("CPL-01", 2)])
        RencanaCPLMK.objects.create(cpl=self.cpl["CPL-02"], mata_kuliah=mk)
        Pertemuan.objects.create(rps=mk.rps.first(), nomor=99)
        teks = " | ".join(hitung.masalah_rps(mk))
        self.assertIn("CPL-02 direncanakan", teks)
        self.assertIn("belum dipetakan", teks)
        self.assertIn("belum ditandai", teks)

class TestDiagnosisCPL(Dasar):
    def test_pilihan_dan_nilai_kosong(self):
        mk, ases = self.buat_mk("P", 3, [("CPL-01", 1)])
        mk.jenis = MataKuliah.Jenis.PILIHAN
        mk.save()
        self.ikut(mk, "20231", [], [])
        r = hitung.capaian_mahasiswa(self.mhs, self.kur)[0]
        self.assertEqual(r["status"], "berjalan")
        self.assertEqual(r["nilai_sementara"], D(0))
        self.assertTrue(r["nilai_tidak_lengkap"])
        self.assertTrue(r["rincian"][0]["cpmk"][0]["subs"][0]["asesmen"][0]["kosong"])
        Nilai.objects.create(pendaftaran=Pendaftaran.objects.get(mahasiswa=self.mhs), asesmen=ases[0], skor=80)
        self.assertEqual(hitung.capaian_mahasiswa(self.mhs, self.kur)[0]["status"], "berjalan")
        mk2, a2 = self.buat_mk("P2", 2, [("CPL-01", 1)])
        mk2.jenis = MataKuliah.Jenis.PILIHAN
        mk2.save()
        self.ikut(mk2, "20232", a2, [50])
        r = hitung.capaian_mahasiswa(self.mhs, self.kur)[0]
        self.assertEqual(r["nilai_sementara"], D(68))
        self.assertEqual(r["status"], "tercapai")

    def test_diagnosis_dan_wajib_belum_terdaftar(self):
        from django.urls import reverse
        mk, a = self.buat_mk("A", 3, [("CPL-01", 1)])
        self.buat_mk("B", 2, [("CPL-01", 1)])
        self.ikut(mk, "20231", a, [40])
        r = hitung.capaian_mahasiswa(self.mhs, self.kur)[0]
        self.assertEqual(r["status"], "berjalan")
        response = self.client.get(reverse("obe:capaian_diagnosis", args=[self.kur.pk]), {"nim": self.mhs.nim, "cpl": "CPL-01"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Belum terdaftar")
        ringkasan = self.client.get(reverse("obe:capaian", args=[self.kur.pk]), {"nim": self.mhs.nim})
        self.assertContains(ringkasan, "MK wajib pendukung")
        self.assertContains(ringkasan, "Lihat diagnosis")
        self.assertContains(response, "B · B")
        self.assertContains(ringkasan, "MK pilihan pendukung lainnya")
        self.assertContains(ringkasan, "Cakupan SKS Pendukung")
        self.assertNotContains(ringkasan, "Capaian terakumulasi")

    def test_nilai_parsial_dan_ulangan_terbaru_kosong(self):
        mk, a = self.buat_mk("A", 3, [("CPL-01", 1)])
        sub = a[0].sub_cpmk
        a[0].persen_dalam_sub = 50
        a[0].save()
        Asesmen.objects.create(sub_cpmk=sub, jenis="uts", persen_dalam_sub=50)
        self.ikut(mk, "20231", a, [80])
        r = hitung.capaian_mahasiswa(self.mhs, self.kur)[0]
        self.assertEqual(r["nilai_sementara"], D(40))
        self.assertEqual(r["status"], "di_bawah_ambang")
        self.assertEqual(sum(x["kosong"] for x in r["rincian"][0]["cpmk"][0]["subs"][0]["asesmen"]), 1)
        self.ikut(mk, "20232", [], [])
        r = hitung.capaian_mahasiswa(self.mhs, self.kur)[0]
        self.assertEqual(r["nilai_sementara"], D(0))
        self.assertEqual(r["status"], "di_bawah_ambang")
        self.assertEqual((r["jumlah_terisi"], r["jumlah_asesmen"]), (0, 2))

class TestAturanCPLTambahan(Dasar):
    def test_nilai_kosong_dan_skor_nol(self):
        mk, ases = self.buat_mk('KOSONG', 3, [('CPL-01',1)])
        kelas,p = self.ikut(mk,'20231',[],[])
        r = hitung.capaian_mahasiswa(self.mhs,self.kur)[0]
        self.assertEqual(r['nilai_sementara'], D(0))
        self.assertEqual(r['status'],'di_bawah_ambang')
        self.assertTrue(r['nilai_tidak_lengkap'])
        Nilai.objects.create(pendaftaran=p,asesmen=ases[0],skor=0)
        r = hitung.capaian_mahasiswa(self.mhs,self.kur)[0]
        self.assertFalse(r['nilai_tidak_lengkap'])
        self.assertEqual(r['nilai_sementara'],D(0))

    def test_ambang_dan_pengulangan_mk(self):
        mk, ases = self.buat_mk('ULANG', 3, [('CPL-01',1)])
        self.ikut(mk,'20231',ases,[30])
        self.ikut(mk,'20232',ases,[56])
        r=hitung.capaian_mahasiswa(self.mhs,self.kur)[0]
        self.assertEqual(r['nilai_sementara'],D(56))
        self.assertEqual(r['status'],'tercapai')
