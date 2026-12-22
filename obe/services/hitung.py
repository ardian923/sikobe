"""Penghubung antara database (models.py) dan rumus murni (bobot.py).

Fungsi di sini membaca data lewat ORM lalu memanggil `bobot`. Tidak ada angka turunan yang
disimpan ke database. Sub-CPMK diberi kunci `str(pk)` karena kode Sub-CPMK hanya unik per CPMK.

Catatan kinerja: ditulis sederhana untuk demo (ada beberapa query per mahasiswa/mata kuliah).
Optimalkan dengan prefetch atau cache bila datanya sudah besar.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal as D
from statistics import median
from typing import Dict, List, Optional, Tuple

from django.db.models import Count, Q, F

from ..models import (Kelas, MataKuliah, Mahasiswa, Nilai, Pendaftaran, Pertemuan,
                      PertemuanAsesmen, RencanaCPLMK, SubCPMK)
from . import bobot


# ------------------------------------------------------------ data rencana MK
def _rps(value):
    """Terima RPS atau kelas; MK hanya bila memiliki tepat satu RPS."""
    if hasattr(value, "rps_id"):
        return value.rps
    if hasattr(value, "mata_kuliah_id") and hasattr(value, "periode"):
        return value
    from ..models import CPMK
    model = CPMK._meta.get_field("rps").remote_field.model
    items = list(model.objects.filter(mata_kuliah=value)[:2])
    if len(items) != 1:
        raise ValueError("Pilih RPS secara eksplisit: mata kuliah harus memiliki tepat satu RPS.")
    return items[0]

def muat_sub(mk: MataKuliah) -> Tuple[List[bobot.SubCPMK], Dict[str, SubCPMK]]:
    """Sub-CPMK suatu mata kuliah dalam bentuk data murni, plus objek modelnya (kunci = str(pk)).
    Jumlah pertemuan dihitung dari baris Pertemuan yang dipetakan ke Sub-CPMK."""
    rps = _rps(mk)
    qs = (SubCPMK.objects.filter(cpmk__rps=rps)
          .select_related("cpmk", "cpmk__rps", "cpl").prefetch_related("asesmen")
          .annotate(n_pertemuan=Count("pertemuan", filter=Q(pertemuan__rps_id=F("cpmk__rps_id")), distinct=True))
          .order_by("cpmk__kode", "kode"))
    subs, objek = [], {}
    for s in qs:
        kunci = str(s.pk)
        subs.append(bobot.SubCPMK(
            kode=kunci, cpmk=s.cpmk.kode, cpl=s.cpl.kode, pertemuan=s.n_pertemuan,
            persen={a.jenis: a.persen_dalam_sub for a in s.asesmen.all()}))
        objek[kunci] = s
    return subs, objek


@dataclass
class BobotRPS:
    subs: List[bobot.SubCPMK]
    objek: Dict[str, SubCPMK]
    bobot_sub: Dict[str, D]                    # kunci Sub-CPMK -> % terhadap MK
    bobot_cpmk: Dict[str, D]                   # kode CPMK -> % terhadap MK
    normalisasi: Dict[Tuple[str, str], D]      # (kunci Sub-CPMK, jenis) -> % terhadap MK


def hitung_bobot(mk: MataKuliah) -> BobotRPS:
    """Untuk tab CPMK, Sub-CPMK, dan Komponen Penilaian. Raise ValueError bila belum ada pertemuan."""
    subs, objek = muat_sub(mk)
    mk = _rps(mk).mata_kuliah
    bs = bobot.bobot_sub_terhadap_mk(subs, mk.sks)
    return BobotRPS(subs, objek, bs, bobot.bobot_cpmk_terhadap_mk(subs, mk.sks),
                    bobot.normalisasi_asesmen(subs, bs))


def masalah_rps(mk: MataKuliah) -> List[str]:
    """Peringatan untuk dosen: hal yang belum lengkap pada RPS."""
    rps = _rps(mk)
    mk = rps.mata_kuliah
    subs, objek = muat_sub(rps)
    masalah: List[str] = []
    tanpa_sub = Pertemuan.objects.filter(rps=rps, sub_cpmk__isnull=True).count()
    if tanpa_sub:
        masalah.append(f"{tanpa_sub} pertemuan belum dipetakan ke Sub-CPMK.")
    ditandai = set(PertemuanAsesmen.objects.filter(pertemuan__rps=rps, asesmen__sub_cpmk_id=F("pertemuan__sub_cpmk_id")).values_list("asesmen_id", flat=True))
    for s in subs:
        label = objek[s.kode].kode
        if s.pertemuan == 0:
            masalah.append(f"{label} belum punya pertemuan.")
        masalah += [f"{label}: {g}" for g in bobot.validasi_persen(s.persen)]
        for a in objek[s.kode].asesmen.all():
            if a.pk not in ditandai:
                masalah.append(f"{label}: {a.get_jenis_display()} belum ditandai di pertemuan mana pun.")
    didukung = {s.cpl for s in subs}
    for r in RencanaCPLMK.objects.filter(mata_kuliah=mk).select_related("cpl"):
        if r.cpl.kode not in didukung:
            masalah.append(f"{r.cpl.kode} direncanakan tetapi belum didukung Sub-CPMK mana pun.")
    return masalah


# ------------------------------------------------------------------ nilai
def _skor(pendaftaran_ids) -> Dict[int, Dict[int, D]]:
    hasil: Dict[int, Dict[int, D]] = defaultdict(dict)
    for n in Nilai.objects.filter(pendaftaran_id__in=list(pendaftaran_ids)):
        hasil[n.pendaftaran_id][n.asesmen_id] = n.skor
    return hasil


def _nilai_sub(subs, objek, skor_peserta: Dict[int, D]) -> Dict[str, D]:
    """Nilai tiap Sub-CPMK untuk satu peserta; skor yang tidak ada dianggap 0."""
    return {
        s.kode: bobot.nilai_sub(s.persen, {a.jenis: skor_peserta.get(a.pk) for a in objek[s.kode].asesmen.all()})
        for s in subs
    }


@dataclass
class HasilPeserta:
    pendaftaran: Pendaftaran
    nilai_sub: Dict[str, D]            # kunci Sub-CPMK -> nilai
    nilai_mk: D
    nilai_cpl: Dict[str, Optional[D]]  # kode CPL -> nilai dari MK ini (None bila tak didukung)


def hitung_kelas(kelas: Kelas) -> List[HasilPeserta]:
    """Nilai semua peserta satu kelas. Raise ValueError bila belum ada pertemuan (isi tab Pertemuan dulu)."""
    mk = kelas.rps.mata_kuliah
    subs, objek = muat_sub(kelas.rps)
    daftar = list(Pendaftaran.objects.filter(kelas=kelas).select_related("mahasiswa").order_by("mahasiswa__nim"))
    skor = _skor(p.pk for p in daftar)
    kode_cpl = sorted({s.cpl for s in subs})
    hasil = []
    for p in daftar:
        ns = _nilai_sub(subs, objek, skor.get(p.pk, {}))
        hasil.append(HasilPeserta(p, ns, bobot.nilai_mk(subs, ns, mk.sks),
                                  {c: bobot.nilai_cpl_dari_mk(subs, ns, c) for c in kode_cpl}))
    return hasil


# ---------------------------------------------------------- capaian: level
def capaian_mahasiswa(mahasiswa: Mahasiswa, kurikulum, sampai_periode: Optional[str] = None) -> List[dict]:
    """Progres tiap CPL untuk satu mahasiswa (level 1). `sampai_periode` memotong sampai semester tertentu.

    MK yang diulang memakai periode terbaru. MK yang direncanakan mendukung CPL tetapi tidak punya
    Sub-CPMK untuk CPL itu dihitung dalam total SKS pendukung, namun tidak ikut sebagai 'ditempuh'."""
    rencana: Dict[str, List[MataKuliah]] = defaultdict(list)
    for r in RencanaCPLMK.objects.filter(cpl__kurikulum=kurikulum).select_related("cpl", "mata_kuliah"):
        rencana[r.cpl.kode].append(r.mata_kuliah)
    daftar = Pendaftaran.objects.filter(mahasiswa=mahasiswa, kelas__rps__mata_kuliah__kurikulum=kurikulum).select_related("kelas", "kelas__rps__mata_kuliah").order_by("kelas__rps__periode__kode", "pk")
    if sampai_periode:
        daftar = daftar.filter(kelas__rps__periode__kode__lte=getattr(sampai_periode, "kode", sampai_periode))
    # Pada periode yang sama gunakan pendaftaran ber-PK terbesar secara deterministik.
    terakhir = {p.kelas.rps.mata_kuliah_id: p for p in daftar}
    skor = _skor(p.pk for p in terakhir.values())
    hasil = []
    for cpl in kurikulum.cpl.all():
        semua_mk = rencana.get(cpl.kode, [])
        wajib = [mk for mk in semua_mk if mk.jenis == MataKuliah.Jenis.WAJIB]
        pilihan = [mk for mk in semua_mk if mk.jenis == MataKuliah.Jenis.PILIHAN and mk.pk in terakhir]
        dipakai = wajib + pilihan
        rincian, ditempuh = [], []
        jumlah_asesmen = jumlah_terisi = 0
        for mk in semua_mk:
            p = terakhir.get(mk.pk)
            subs, objek = muat_sub(p.kelas.rps) if p else ([], {})
            pendukung = [s for s in subs if s.cpl == cpl.kode]
            nilai = None
            cpmk = []
            if p:
                nilai_peserta = skor.get(p.pk, {})
                ns = _nilai_sub(subs, objek, nilai_peserta)
                nilai = bobot.nilai_cpl_dari_mk(subs, ns, cpl.kode)
                jumlah_asesmen += sum(1 for s in pendukung for a in objek[s.kode].asesmen.all())
                jumlah_terisi += sum(1 for s in pendukung for a in objek[s.kode].asesmen.all() if a.pk in nilai_peserta)
                for kode in dict.fromkeys(s.cpmk for s in pendukung):
                    bagian = [s for s in pendukung if s.cpmk == kode]
                    sub_detail = []
                    for s in bagian:
                        assessments = [{"objek": a, "skor": nilai_peserta.get(a.pk),
                                        "kosong": a.pk not in nilai_peserta}
                                       for a in objek[s.kode].asesmen.all()]
                        sub_detail.append({"objek": objek[s.kode], "nilai": ns[s.kode], "asesmen": assessments, "pertemuan": s.pertemuan, "bobot": (D(s.pertemuan) / sum(x.pertemuan for x in subs) * 100) if sum(x.pertemuan for x in subs) else None})
                    cpmk.append({"kode": kode, "deskripsi": objek[bagian[0].kode].cpmk.deskripsi, "nilai": bobot.nilai_cpmk(bagian, ns, kode), "subs": sub_detail})
                if nilai is not None:
                    ditempuh.append((mk.sks, nilai))
            rincian.append({"mk": mk, "pendaftaran": p, "nilai": nilai, "cpmk": cpmk})
        total_sks = sum(sks for sks, _ in ditempuh)
        for r in rincian:
            r["bobot_sks"] = D(r["mk"].sks) / D(total_sks) * 100 if r["nilai"] is not None and total_sks else None
        pr = bobot.progres_cpl(sum(mk.sks for mk in dipakai), ditempuh)
        lengkap = all(mk.pk in terakhir for mk in wajib) and (bool(wajib) or sum(mk.sks for mk in pilihan) > 3)
        if pr["nilai_sementara"] is None:
            status = "belum_ditempuh"
        elif not lengkap:
            status = "berjalan"
        else:
            status = "tercapai" if pr["nilai_sementara"] is not None and pr["nilai_sementara"] >= kurikulum.prodi.ambang_cpl else "di_bawah_ambang"
        hasil.append({"cpl": cpl.kode, "objek_cpl": cpl, **pr, "status": status,
                      "rincian": rincian, "lengkap": lengkap, "ada_pilihan": any(mk.jenis == MataKuliah.Jenis.PILIHAN for mk in semua_mk), "cakupan_wajib": (D(sum(mk.sks for mk in wajib if mk.pk in terakhir)) * 100 / D(sum(mk.sks for mk in wajib))) if sum(mk.sks for mk in wajib) else None, "ada_mk_wajib": bool(wajib), "wajib_total": len(wajib), "wajib_diambil": sum(mk.pk in terakhir for mk in wajib), "jumlah_rendah": sum(r["nilai"] is not None and r["nilai"] < kurikulum.prodi.ambang_cpl for r in rincian),
                      "jumlah_asesmen": jumlah_asesmen, "jumlah_terisi": jumlah_terisi,
                      "nilai_tidak_lengkap": jumlah_terisi < jumlah_asesmen})
    return hasil

def _statistik(nilai: List[D], ambang: D) -> dict:
    if not nilai:
        return {"rata": None, "min": None, "median": None, "maks": None, "tercapai": None}
    return {"rata": sum(nilai, D(0)) / len(nilai), "min": min(nilai), "median": median(nilai),
            "maks": max(nilai), "tercapai": bobot.persen_tercapai(nilai, ambang)}


def capaian_kelas(kelas: Kelas) -> dict:
    """Kontribusi satu kelas terhadap CPL dan Sub-CPMK (level 2). Ambang diambil dari prodi."""
    prodi = kelas.rps.mata_kuliah.kurikulum.prodi
    hasil = hitung_kelas(kelas)
    _, objek = muat_sub(kelas.rps)
    per_cpl = defaultdict(list)
    per_sub = defaultdict(list)
    for h in hasil:
        for c, n in h.nilai_cpl.items():
            if n is not None:
                per_cpl[c].append(n)
        for k, n in h.nilai_sub.items():
            per_sub[k].append(n)
    return {
        "peserta": len(hasil),
        "rata_nilai_mk": (sum((h.nilai_mk for h in hasil), D(0)) / len(hasil)) if hasil else None,
        "cpl": {c: _statistik(v, prodi.ambang_cpl) for c, v in per_cpl.items()},
        "sub_cpmk": {objek[k].label: _statistik(v, prodi.ambang_sub_cpmk) for k, v in per_sub.items()},
        "sub_cpl": {objek[k].label: objek[k].cpl.kode for k in per_sub},
    }


def capaian_kelompok(daftar_mahasiswa, kurikulum, sampai_periode: Optional[str] = None) -> List[dict]:
    """Capaian satu angkatan/kelompok per CPL (level 3): rata-rata, persen tercapai, sebaran."""
    ambang = kurikulum.prodi.ambang_cpl
    batas = sorted({D(ambang), D(70), D(85)})  # sebaran: < ambang, ..., >= batas terbesar
    nilai = defaultdict(list)
    cakupan = defaultdict(list)
    # Pertahankan urutan dan duplikasi input: keduanya memengaruhi rata-rata.
    mahasiswa = list(daftar_mahasiswa)
    rencana = defaultdict(list)
    for r in RencanaCPLMK.objects.filter(cpl__kurikulum=kurikulum).select_related("cpl", "mata_kuliah"):
        rencana[r.cpl.kode].append(r.mata_kuliah)
    mk_ids = {mk.pk for daftar in rencana.values() for mk in daftar}
    subs_per_mk = defaultdict(list)
    objek = {}
    qs = (SubCPMK.objects.filter(cpmk__rps__mata_kuliah_id__in=mk_ids)
          .select_related("cpmk", "cpmk__rps", "cpl").prefetch_related("asesmen")
          .annotate(n_pertemuan=Count("pertemuan", filter=Q(pertemuan__rps_id=F("cpmk__rps_id")), distinct=True))
          .order_by("cpmk__kode", "kode"))
    for s in qs:
        kunci = str(s.pk)
        subs_per_mk[s.cpmk.rps_id].append(bobot.SubCPMK(
            kode=kunci, cpmk=s.cpmk.kode, cpl=s.cpl.kode, pertemuan=s.n_pertemuan,
            persen={a.jenis: a.persen_dalam_sub for a in s.asesmen.all()}))
        objek[kunci] = s
    daftar = Pendaftaran.objects.filter(
        mahasiswa_id__in={m.pk for m in mahasiswa},
        kelas__rps__mata_kuliah__kurikulum=kurikulum,
    ).select_related("kelas", "kelas__rps").order_by("kelas__rps__periode__kode", "pk")
    if sampai_periode:
        daftar = daftar.filter(kelas__rps__periode__kode__lte=getattr(sampai_periode, "kode", sampai_periode))
    terakhir = defaultdict(dict)
    for p in daftar:
        terakhir[p.mahasiswa_id][p.kelas.rps.mata_kuliah_id] = p
    skor = _skor(p.pk for per_mk in terakhir.values() for p in per_mk.values())
    cpls = list(kurikulum.cpl.all())
    for m in mahasiswa:
        diambil = terakhir[m.pk]
        for cpl in cpls:
            semua_mk = rencana.get(cpl.kode, [])
            dipakai = [mk for mk in semua_mk if mk.jenis == MataKuliah.Jenis.WAJIB]
            dipakai += [mk for mk in semua_mk if mk.jenis == MataKuliah.Jenis.PILIHAN and mk.pk in diambil]
            ditempuh = []
            for mk in semua_mk:
                p = diambil.get(mk.pk)
                if p:
                    subs = subs_per_mk[p.kelas.rps_id]
                    ns = _nilai_sub(subs, objek, skor.get(p.pk, {}))
                    n = bobot.nilai_cpl_dari_mk(subs, ns, cpl.kode)
                    if n is not None:
                        ditempuh.append((mk.sks, n))
            pr = bobot.progres_cpl(sum(mk.sks for mk in dipakai), ditempuh)
            cakupan[cpl.kode].append(pr["cakupan"])
            if pr["nilai_sementara"] is not None:
                nilai[cpl.kode].append(pr["nilai_sementara"])
    hasil = []
    for cpl in cpls:
        n = nilai[cpl.kode]
        sebaran = [0] * (len(batas) + 1)
        for x in n:
            sebaran[sum(1 for b in batas if x >= b)] += 1
        hasil.append({"cpl": cpl.kode, "rata_nilai": (sum(n, D(0)) / len(n)) if n else None,
                      "rata_cakupan": (sum(cakupan[cpl.kode], D(0)) / len(cakupan[cpl.kode])) if cakupan[cpl.kode] else None,
                      "tercapai": bobot.persen_tercapai(n, ambang), "batas": batas, "sebaran": sebaran})
    return hasil


# Alias publik untuk dipakai view
skor_per_pendaftaran = _skor
nilai_sub_peserta = _nilai_sub
