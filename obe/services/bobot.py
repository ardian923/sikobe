"""Perhitungan bobot dan capaian OBE.

Modul ini murni Python (tanpa Django) agar mudah diuji. Semua angka memakai
Decimal; pembulatan hanya dilakukan saat ditampilkan (lihat `bulatkan`).

Rumus yang dipakai (semua bobot dalam persen, 0-100):

1. Bobot Sub-CPMK terhadap MK   = SKS x pertemuan Sub-CPMK / jumlah SKS x pertemuan semua Sub-CPMK
2. Bobot CPMK terhadap MK       = jumlah bobot Sub-CPMK di dalamnya (= pertemuan CPMK / total pertemuan)
3. Normalisasi asesmen          = persen asesmen dalam Sub-CPMK x bobot Sub-CPMK terhadap MK
4. Nilai Sub-CPMK               = jumlah (skor asesmen x persen dalam Sub-CPMK); skor kosong = 0
5. Nilai CPL dari satu MK       = rata-rata berbobot pertemuan nilai Sub-CPMK yang mendukung CPL itu
6. Nilai akhir CPL (lintas MK)  = rata-rata berbobot SKS nilai CPL dari tiap MK pendukung
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from typing import Callable, Dict, Hashable, Iterable, List, Mapping, Optional, Sequence, Tuple

D = Decimal
SERATUS = D(100)
AMBANG_DEFAULT = D(56)

# Enam jenis asesmen tetap; satu Sub-CPMK memakai 1 sampai 6 di antaranya.
JENIS_ASESMEN = ("aktivitas", "proyek", "tugas", "quiz", "uts", "uas")


def bulatkan(nilai, digit: int = 2) -> Decimal:
    """Pembulatan setengah ke atas, hanya untuk tampilan."""
    return D(nilai).quantize(D(1).scaleb(-digit), rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class SubCPMK:
    kode: str
    cpmk: str
    cpl: str
    pertemuan: int  # dihitung dari jumlah baris Pertemuan yang dipetakan
    persen: Mapping[str, Decimal] = field(default_factory=dict)  # jenis -> persen dalam Sub-CPMK


# ---------------------------------------------------------------- validasi
def validasi_persen(persen: Mapping[str, Decimal]) -> List[str]:
    """Daftar kesalahan rencana asesmen satu Sub-CPMK (kosong bila valid)."""
    galat: List[str] = []
    if not 1 <= len(persen) <= len(JENIS_ASESMEN):
        galat.append("Jumlah jenis asesmen harus 1 sampai 6.")
    for jenis, nilai in persen.items():
        if jenis not in JENIS_ASESMEN:
            galat.append(f"Jenis asesmen tidak dikenal: {jenis}.")
        if not 0 <= D(nilai) <= SERATUS:
            galat.append(f"Persentase {jenis} harus antara 0 dan 100.")
    total = sum((D(v) for v in persen.values()), D(0))
    if persen and total != SERATUS:
        galat.append(f"Total persentase harus 100, saat ini {total}.")
    return galat


# ------------------------------------------------------------------ bobot
def bobot_sub_terhadap_mk(subs: Sequence[SubCPMK], sks: int) -> Dict[str, Decimal]:
    """Bobot tiap Sub-CPMK terhadap mata kuliah, dalam persen (tanpa pembulatan)."""
    beban = {s.kode: D(sks) * D(s.pertemuan) for s in subs}
    total = sum(beban.values(), D(0))
    if total == 0:
        raise ValueError("Belum ada pertemuan yang dipetakan ke Sub-CPMK.")
    return {kode: nilai / total * SERATUS for kode, nilai in beban.items()}


def bobot_cpmk_terhadap_mk(subs: Sequence[SubCPMK], sks: int) -> Dict[str, Decimal]:
    """Bobot CPMK = jumlah bobot Sub-CPMK di bawahnya."""
    bobot_sub = bobot_sub_terhadap_mk(subs, sks)
    hasil: Dict[str, Decimal] = {}
    for s in subs:
        hasil[s.cpmk] = hasil.get(s.cpmk, D(0)) + bobot_sub[s.kode]
    return hasil


def normalisasi_asesmen(
    subs: Sequence[SubCPMK], bobot_sub: Mapping[str, Decimal]
) -> Dict[Tuple[str, str], Decimal]:
    """(kode Sub-CPMK, jenis) -> persen asesmen terhadap nilai mata kuliah."""
    return {
        (s.kode, jenis): D(persen) * bobot_sub[s.kode] / SERATUS
        for s in subs
        for jenis, persen in s.persen.items()
    }


# ------------------------------------------------------------------ nilai
def nilai_sub(persen: Mapping[str, Decimal], skor: Mapping[str, Optional[Decimal]]) -> Decimal:
    """Nilai Sub-CPMK satu mahasiswa. Skor yang kosong dianggap 0."""
    total = D(0)
    for jenis, p in persen.items():
        nilai = skor.get(jenis)
        total += (D(nilai) if nilai is not None else D(0)) * D(p) / SERATUS
    return total


def _rata_berbobot(pasangan: Iterable[Tuple[Decimal, Decimal]]) -> Optional[Decimal]:
    pasangan = list(pasangan)
    total_bobot = sum((b for b, _ in pasangan), D(0))
    if total_bobot == 0:
        return None
    return sum((b * n for b, n in pasangan), D(0)) / total_bobot


def nilai_cpmk(subs: Sequence[SubCPMK], nilai_sub_per_kode: Mapping[str, Decimal], cpmk: str):
    """Rata-rata nilai Sub-CPMK milik CPMK itu, berbobot pertemuan. None bila tidak ada."""
    return _rata_berbobot(
        (D(s.pertemuan), D(nilai_sub_per_kode[s.kode])) for s in subs if s.cpmk == cpmk
    )


def nilai_cpl_dari_mk(subs: Sequence[SubCPMK], nilai_sub_per_kode: Mapping[str, Decimal], cpl: str):
    """Nilai CPL yang berasal dari satu mata kuliah: hanya Sub-CPMK yang mendukung CPL itu."""
    return _rata_berbobot(
        (D(s.pertemuan), D(nilai_sub_per_kode[s.kode])) for s in subs if s.cpl == cpl
    )


def nilai_mk(subs: Sequence[SubCPMK], nilai_sub_per_kode: Mapping[str, Decimal], sks: int = 1) -> Decimal:
    bobot = bobot_sub_terhadap_mk(subs, sks)
    return sum((D(nilai_sub_per_kode[s.kode]) * bobot[s.kode] / SERATUS for s in subs), D(0))


def nilai_akhir_cpl(kontribusi: Sequence[Tuple[int, Decimal]]) -> Optional[Decimal]:
    """kontribusi = [(SKS MK, nilai CPL dari MK itu), ...] untuk SEMUA MK pendukung CPL."""
    return _rata_berbobot((D(sks), D(nilai)) for sks, nilai in kontribusi)


# ----------------------------------------------------- progres per mahasiswa
def progres_cpl(total_sks_pendukung: int, ditempuh: Sequence[Tuple[int, Decimal]]) -> Dict[str, Optional[Decimal]]:
    """Progres satu CPL untuk satu mahasiswa pada suatu semester.

    total_sks_pendukung : jumlah SKS seluruh MK yang direncanakan mendukung CPL.
    ditempuh            : [(SKS MK, nilai CPL dari MK itu)] untuk MK yang sudah ditempuh
                          (nilai terakhir bila MK diulang).
    """
    sks_ditempuh = sum((D(sks) for sks, _ in ditempuh), D(0))
    cakupan = sks_ditempuh / D(total_sks_pendukung) * SERATUS if total_sks_pendukung else D(0)
    sementara = _rata_berbobot((D(sks), D(nilai)) for sks, nilai in ditempuh)
    terakumulasi = cakupan * sementara / SERATUS if sementara is not None else D(0)
    return {"cakupan": cakupan, "nilai_sementara": sementara, "terakumulasi": terakumulasi}


def status_cpl(nilai_sementara: Optional[Decimal], cakupan: Decimal, ambang: Decimal = AMBANG_DEFAULT) -> str:
    if nilai_sementara is None:
        return "belum_ditempuh"
    if D(nilai_sementara) < D(ambang):
        return "di_bawah_ambang"
    return "tercapai" if cakupan >= SERATUS else "berjalan"


# ------------------------------------------------------------ level kelas dst
def persen_tercapai(nilai: Sequence[Decimal], ambang: Decimal = AMBANG_DEFAULT) -> Optional[Tuple[int, int, Decimal]]:
    """(jumlah tercapai, jumlah peserta, persen). None bila tidak ada peserta."""
    if not nilai:
        return None
    lulus = sum(1 for n in nilai if D(n) >= D(ambang))
    return lulus, len(nilai), D(lulus) / D(len(nilai)) * SERATUS


def terakhir_per_kunci(
    item: Iterable, kunci: Callable[[object], Hashable], periode: Callable[[object], str]
) -> Dict[Hashable, object]:
    """Ambil item dengan periode terbaru untuk tiap kunci (mis. nilai terakhir MK yang diulang).
    Periode berformat tahun+semester, contoh '20232', dibandingkan sebagai teks."""
    hasil: Dict[Hashable, object] = {}
    for x in item:
        k = kunci(x)
        if k not in hasil or str(periode(x)) > str(periode(hasil[k])):
            hasil[k] = x
    return hasil
