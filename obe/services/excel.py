"""Template Excel mata kuliah (kode, nama, SKS, jenis, matriks CPL) dan pembacanya.

Murni openpyxl, tanpa Django, sehingga mudah diuji."""
from __future__ import annotations

from io import BytesIO
from typing import Dict, Iterable, List, Sequence, Set, Tuple

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

KOLOM_TETAP = ["Kode MK", "Nama MK", "SKS", "Jenis (Wajib/Pilihan)"]
TANDA = {"x", "v", "✓", "1", "y", "ya"}
JENIS = {"wajib": "W", "w": "W", "pilihan": "P", "p": "P"}
BARIS_MAKS = 500


def buat_template(kode_cpl: Sequence[str], mata_kuliah: Iterable[Tuple[str, str, int, str, Set[str]]] = ()) -> bytes:
    """mata_kuliah = [(kode, nama, sks, 'Wajib'|'Pilihan', {kode CPL tercentang})] untuk mengisi data yang sudah ada."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Mata Kuliah"
    ws.append(KOLOM_TETAP + list(kode_cpl))
    for kode, nama, sks, jenis, cpl in mata_kuliah:
        ws.append([kode, nama, sks, jenis] + ["x" if c in cpl else "" for c in kode_cpl])
    for sel in ws[1]:
        sel.font = Font(bold=True, color="FFFFFF")
        sel.fill = PatternFill("solid", fgColor="0F766E")
        sel.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    for i, lebar in enumerate([14, 44, 7, 22] + [9] * len(kode_cpl), 1):
        ws.column_dimensions[get_column_letter(i)].width = lebar
    ws.freeze_panes = "E2"
    dv_jenis = DataValidation(type="list", formula1='"Wajib,Pilihan"', allow_blank=True)
    ws.add_data_validation(dv_jenis)
    dv_jenis.add(f"D2:D{BARIS_MAKS}")
    if kode_cpl:
        dv_cpl = DataValidation(type="list", formula1='"x"', allow_blank=True)
        ws.add_data_validation(dv_cpl)
        dv_cpl.add(f"E2:{get_column_letter(4 + len(kode_cpl))}{BARIS_MAKS}")
    petunjuk = wb.create_sheet("Petunjuk")
    for baris in ["Isi satu mata kuliah per baris pada lembar 'Mata Kuliah'.",
                  "Kode MK dan Nama MK wajib diisi; SKS berupa angka bulat positif.",
                  "Jenis: Wajib atau Pilihan (kosong dianggap Wajib).",
                  "Beri tanda x pada kolom CPL yang dibebankan ke mata kuliah itu (rencana kurikulum).",
                  "Jangan mengubah judul kolom."]:
        petunjuk.append([baris])
    petunjuk.column_dimensions["A"].width = 90
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _teks(v) -> str:
    return "" if v is None else str(v).strip()


def baca_template(berkas, kode_cpl: Sequence[str]) -> Tuple[List[Dict], List[str]]:
    """Baca berkas unggahan. Mengembalikan (baris valid, daftar galat). Bila ada galat, jangan simpan apa pun."""
    try:
        ws = load_workbook(berkas, data_only=True).worksheets[0]
    except Exception:
        return [], ["Berkas tidak dapat dibaca. Gunakan berkas .xlsx dari template."]
    semua = list(ws.iter_rows(values_only=True))
    if not semua:
        return [], ["Berkas kosong."]
    judul = [_teks(h) for h in semua[0]]
    galat: List[str] = []
    if judul[:4] != KOLOM_TETAP:
        return [], ["Judul kolom tidak sesuai template. Unduh template terbaru lalu isi kembali."]
    kolom_cpl = {i: h for i, h in enumerate(judul) if i >= 4 and h}
    asing = [h for h in kolom_cpl.values() if h not in kode_cpl]
    if asing:
        galat.append("Kolom CPL tidak dikenal pada kurikulum ini: " + ", ".join(asing) + ".")
    baris: List[Dict] = []
    terlihat: Set[str] = set()
    for no, r in enumerate(semua[1:], start=2):
        r = list(r) + [None] * (len(judul) - len(r))
        if all(_teks(v) == "" for v in r):
            continue
        kode, nama = _teks(r[0]), _teks(r[1])
        if not kode or not nama:
            galat.append(f"Baris {no}: kode dan nama mata kuliah wajib diisi.")
            continue
        if kode in terlihat:
            galat.append(f"Baris {no}: kode {kode} muncul lebih dari sekali.")
        terlihat.add(kode)
        try:
            sks = int(float(_teks(r[2])))
            if sks <= 0:
                raise ValueError
        except ValueError:
            galat.append(f"Baris {no}: SKS harus berupa angka bulat positif.")
            continue
        jenis_teks = _teks(r[3]).lower()
        if jenis_teks and jenis_teks not in JENIS:
            galat.append(f"Baris {no}: jenis harus Wajib atau Pilihan.")
            continue
        cpl = {h for i, h in kolom_cpl.items() if h in kode_cpl and _teks(r[i]).lower() in TANDA}
        baris.append({"kode": kode, "nama": nama, "sks": sks, "jenis": JENIS.get(jenis_teks, "W"), "cpl": cpl})
    return baris, galat
