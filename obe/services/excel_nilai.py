"""Template Excel nilai (satu kelas) dan pembacanya. Murni openpyxl, tanpa Django.

Lembar tersembunyi `_meta` menyimpan id kelas, versi rencana asesmen, dan id asesmen tiap kolom,
sehingga berkas unggahan dapat diverifikasi terhadap rencana yang berlaku."""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
from io import BytesIO
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

KOLOM_TETAP = ["NIM", "Nama"]
BARIS_MAKS = 500


def buat_template(label: Sequence[str], asesmen_ids: Sequence[int], kelas_id: int, versi: str,
                  peserta: Iterable[Tuple[str, str, Sequence[Optional[Decimal]]]] = ()) -> bytes:
    """peserta = [(nim, nama, [skor per kolom atau None])] untuk mengisi data yang sudah ada."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Nilai"
    ws.append(KOLOM_TETAP + list(label))
    for nim, nama, skor in peserta:
        ws.append([nim, nama] + [None if s is None else float(s) for s in skor])
    for sel in ws[1]:
        sel.font = Font(bold=True, color="FFFFFF")
        sel.fill = PatternFill("solid", fgColor="0F766E")
        sel.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws.row_dimensions[1].height = 48
    for i, lebar in enumerate([14, 34] + [14] * len(label), 1):
        ws.column_dimensions[get_column_letter(i)].width = lebar
    ws.freeze_panes = "C2"
    for i in range(1, BARIS_MAKS + 1):  # NIM sebagai teks agar angka nol di depan tidak hilang
        ws.cell(row=i + 1, column=1).number_format = "@"
    if label:
        dv = DataValidation(type="decimal", operator="between", formula1="0", formula2="100", allow_blank=True,
                            showErrorMessage=True, errorTitle="Nilai tidak valid", error="Isi angka 0 sampai 100.")
        ws.add_data_validation(dv)
        dv.add(f"C2:{get_column_letter(2 + len(label))}{BARIS_MAKS}")
    meta = wb.create_sheet("_meta")
    meta.append(["kelas_id", kelas_id])
    meta.append(["versi", versi])
    meta.append(["asesmen_ids"] + list(asesmen_ids))
    meta.sheet_state = "hidden"
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _teks(v) -> str:
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return str(v).strip()


def _skor(v) -> Optional[Decimal]:
    t = _teks(v).replace(",", ".")
    if t == "":
        return None
    d = Decimal(t)  # InvalidOperation bila bukan angka
    if not d.is_finite():
        raise InvalidOperation
    return d


def baca_template(berkas, kelas_id: int, versi: str, asesmen_ids: Sequence[int], label: Sequence[str]
                  ) -> Tuple[List[Dict], List[str], List[str]]:
    """Mengembalikan (baris, galat, peringatan). Bila galat tidak kosong, jangan simpan apa pun.
    baris = [{'nim', 'nama', 'skor': {id asesmen: Decimal | None}}]; sel kosong menjadi None."""
    try:
        wb = load_workbook(berkas, data_only=True)
    except Exception:
        return [], ["Berkas tidak dapat dibaca. Gunakan berkas .xlsx dari template."], []
    if "_meta" not in wb.sheetnames or "Nilai" not in wb.sheetnames:
        return [], ["Template tidak dikenali. Unduh template dari halaman kelas ini."], []
    meta = {_teks(r[0]): [c for c in r[1:] if c is not None] for r in wb["_meta"].iter_rows(values_only=True) if r and r[0]}
    if _teks((meta.get("kelas_id") or [""])[0]) != str(kelas_id):
        return [], ["Template ini untuk kelas lain. Unduh template dari kelas ini."], []
    if _teks((meta.get("versi") or [""])[0]) != versi or [int(x) for x in meta.get("asesmen_ids", [])] != list(asesmen_ids):
        return [], ["Rencana asesmen sudah berubah sejak template diunduh. Unduh template terbaru."], []
    semua = list(wb["Nilai"].iter_rows(values_only=True))
    judul = [_teks(h) for h in semua[0]] if semua else []
    if judul[:2] != KOLOM_TETAP or judul[2:2 + len(label)] != list(label):
        return [], ["Judul kolom diubah. Jangan mengubah judul kolom pada template."], []
    galat: List[str] = []
    peringatan: List[str] = []
    baris: List[Dict] = []
    terlihat = set()
    for no, r in enumerate(semua[1:], start=2):
        r = list(r) + [None] * (2 + len(label) - len(r))
        nim, nama = _teks(r[0]), _teks(r[1])
        sel = r[2:2 + len(label)]
        if not nim and not nama and all(_teks(v) == "" for v in sel):
            continue
        if not nim:
            galat.append(f"Baris {no}: NIM wajib diisi.")
            continue
        if nim in terlihat:
            galat.append(f"Baris {no}: NIM {nim} muncul lebih dari sekali.")
            continue
        terlihat.add(nim)
        skor: Dict[int, Optional[Decimal]] = {}
        for aid, nama_kolom, v in zip(asesmen_ids, label, sel):
            try:
                d = _skor(v)
            except InvalidOperation:
                galat.append(f"Baris {no} ({nim}), kolom {nama_kolom}: bukan angka.")
                continue
            if d is not None and not 0 <= d <= 100:
                galat.append(f"Baris {no} ({nim}), kolom {nama_kolom}: nilai harus 0 sampai 100.")
                continue
            skor[aid] = d
        kosong = sum(1 for d in skor.values() if d is None)
        if kosong:
            peringatan.append(f"Baris {no} ({nim}): {kosong} sel kosong dianggap 0.")
        baris.append({"nim": nim, "nama": nama, "skor": skor})
    return baris, galat, peringatan
