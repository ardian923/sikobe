"""Membaca dan memvalidasi matriks rencana asesmen (jenis asesmen x Sub-CPMK) dari isian form.

Nama field: p_<kunci Sub-CPMK>_<jenis>. Kosong atau 0 berarti jenis itu tidak dipakai. Sub-CPMK yang
punya isian harus berjumlah 100 dan memakai 1 sampai 6 jenis; Sub-CPMK tanpa isian dibiarkan (draf)."""
from decimal import Decimal, InvalidOperation
from typing import Dict, List, Mapping, Sequence, Tuple

from . import bobot


def _angka(teks) -> Decimal:
    t = ("" if teks is None else str(teks)).strip().replace(",", ".")
    if t == "":
        return Decimal(0)
    try:
        v = Decimal(t)
    except InvalidOperation:
        raise ValueError(t)
    if not v.is_finite():
        raise ValueError(t)
    return v


def baca_matriks(data: Mapping[str, str], kunci_sub: Sequence[str]) -> Tuple[Dict[str, Dict[str, Decimal]], Dict[str, List[str]]]:
    """Mengembalikan (bersih, galat). bersih[kunci] = {jenis: persen > 0}; galat[kunci] = daftar pesan."""
    bersih: Dict[str, Dict[str, Decimal]] = {}
    galat: Dict[str, List[str]] = {}
    for kunci in kunci_sub:
        isi: Dict[str, Decimal] = {}
        pesan: List[str] = []
        for jenis in bobot.JENIS_ASESMEN:
            try:
                v = _angka(data.get(f"p_{kunci}_{jenis}", ""))
            except ValueError:
                pesan.append(f"Persentase {jenis} bukan angka.")
                continue
            if v < 0 or v > 100:
                pesan.append(f"Persentase {jenis} harus antara 0 dan 100.")
            elif v > 0:
                isi[jenis] = v
        if isi and not pesan:
            pesan += bobot.validasi_persen(isi)
        bersih[kunci] = isi
        if pesan:
            galat[kunci] = pesan
    return bersih, galat
