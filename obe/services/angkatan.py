"""Tahun angkatan mahasiswa, diambil dari NIM. Murni Python, tanpa Django."""
from typing import Optional


def tahun_angkatan(nim: Optional[str]) -> Optional[int]:
    """Karakter ke-5 dan ke-6 NIM adalah dua digit tahun masuk (abad 2000-an).

    'A1C024010' -> 2024. Mengembalikan None bila NIM terlalu pendek atau karakter itu bukan angka."""
    t = (nim or "").strip()
    dua = t[4:6]
    if len(t) < 6 or len(dua) != 2 or any(c not in "0123456789" for c in dua):
        return None
    return 2000 + int(dua)
