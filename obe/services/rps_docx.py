"""Pembuat dokumen RPS (Word, landscape A4). Murni python-docx, tanpa Django.

Masukan berupa dict biasa (lihat `data_rps` di services/rps.py yang mengisinya dari database):
  kementerian, universitas, prodi, jenis, kode, nama, dosen, deskripsi_mk,
  cpl: [(kode, deskripsi, didukung mata kuliah ini: bool)]   semua CPL program studi
  cpmk: [{kode, deskripsi, sub: [{kode, deskripsi}]}]
  sdgs (opsional): [(nomor, deskripsi)]            SDGs unik yang didukung; kosong atau tidak ada = bagian dihilangkan
  matriks: {cpl: [kode], baris: [{kode, level 0|1, centang: {kode CPL}}]}
  penilaian: {sub: [kode], baris: [(label jenis, [persen atau None per Sub-CPMK])]}
  mingguan: [{pekan, sub, indikator, teknik, metode_luring, aktivitas_daring, materi}]
            indikator, metode_luring dan aktivitas_daring opsional untuk data lama
"""
from __future__ import annotations

from decimal import Decimal
from io import BytesIO
from typing import Iterable, List

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

FONT = "Times New Roman"
LEBAR = 25.7  # cm, lebar isi: A4 landscape dengan margin 2 cm
TENGAH = WD_ALIGN_PARAGRAPH.CENTER
CENTANG = "√"

URUTAN_JENIS = ["aktivitas", "proyek", "tugas", "quiz", "uts", "uas"]
NAMA_JENIS = {"aktivitas": "Aktivitas partisipatif", "proyek": "Hasil proyek", "tugas": "Tugas",
              "quiz": "Kuis", "uts": "UTS", "uas": "UAS"}


# ----------------------------------------------------------- teks pembantu
def gabung_nama(nama: List[str]) -> str:
    """['Kuis'] -> 'Kuis'; dua -> 'A dan B'; tiga -> 'A, B dan C'."""
    if len(nama) <= 1:
        return "".join(nama)
    return ", ".join(nama[:-1]) + " dan " + nama[-1]


def teknik_penilaian(jenis: Iterable[str], materi: str) -> str:
    """Contoh: ('quiz','tugas'), 'Neraca massa' -> 'Kuis dan Tugas mengenai: Neraca massa'."""
    urut = [NAMA_JENIS[j] for j in URUTAN_JENIS if j in set(jenis)]
    if not urut:
        return ""
    teks = gabung_nama(urut)
    return f"{teks} mengenai: {materi.strip()}" if materi and materi.strip() else teks


def _persen(v) -> str:
    if v is None:
        return ""
    v = Decimal(v)
    return "" if v == 0 else format(v.normalize(), "f").replace(".", ",")


# --------------------------------------------------------- pembantu python-docx
def _font_asia(elemen_rpr):
    rf = elemen_rpr.find(qn("w:rFonts"))
    if rf is None:
        rf = OxmlElement("w:rFonts")
        elemen_rpr.insert(0, rf)
    for a in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
        rf.attrib.pop(qn(a), None)
    for a in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        rf.set(qn(a), FONT)


def _siapkan_gaya(doc):
    normal = doc.styles["Normal"]
    normal.font.name, normal.font.size = FONT, Pt(11)
    _font_asia(normal.element.get_or_add_rPr())
    normal.paragraph_format.space_after = Pt(4)
    for nama, ukuran, sebelum in (("Heading 1", 12, 14), ("Heading 2", 11, 8)):
        g = doc.styles[nama]
        g.font.name, g.font.size, g.font.bold = FONT, Pt(ukuran), True
        g.font.color.rgb = RGBColor(0, 0, 0)
        _font_asia(g.element.get_or_add_rPr())
        g.paragraph_format.space_before, g.paragraph_format.space_after = Pt(sebelum), Pt(4)
        g.paragraph_format.keep_with_next = True


def _isi(sel, teks="", tebal=False, rata=None, ukuran=10, miring=False, indent=None, tengah=False):
    p = sel.paragraphs[0]
    for r in list(p.runs):
        r._element.getparent().remove(r._element)
    p.paragraph_format.space_before, p.paragraph_format.space_after = Pt(2), Pt(2)
    if rata is not None:
        p.alignment = rata
    if indent:
        p.paragraph_format.left_indent = Cm(indent)
    r = p.add_run(teks)
    r.bold, r.italic, r.font.size = tebal, miring, Pt(ukuran)
    sel.vertical_alignment = WD_ALIGN_VERTICAL.CENTER if tengah else WD_ALIGN_VERTICAL.TOP


def _warna(sel, hex_="D9D9D9"):
    tc_pr = sel._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_)
    tc_pr.append(shd)


def _gabung(a, b, teks, **kw):
    m = a.merge(b)
    for p in m.paragraphs[1:]:
        p._element.getparent().remove(p._element)
    _isi(m, teks, **kw)
    return m


def _tabel(doc, baris: int, lebar: List[float]):
    t = doc.add_table(rows=baris, cols=len(lebar))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    for i, w in enumerate(lebar):
        t.columns[i].width = Cm(w)
        for sel in t.columns[i].cells:
            sel.width = Cm(w)
    return t


def _baris_tanda(baris, header=False):
    tr_pr = baris._tr.get_or_add_trPr()
    if header:
        h = OxmlElement("w:tblHeader")
        h.set(qn("w:val"), "true")
        tr_pr.append(h)
    c = OxmlElement("w:cantSplit")
    c.set(qn("w:val"), "true")
    tr_pr.append(c)


def _garis_bawah(p):
    ppr = p._p.get_or_add_pPr()
    bdr = OxmlElement("w:pBdr")
    bawah = OxmlElement("w:bottom")
    for k, v in (("w:val", "single"), ("w:sz", "12"), ("w:space", "4"), ("w:color", "000000")):
        bawah.set(qn(k), v)
    bdr.append(bawah)
    ppr.append(bdr)


def _nomor_halaman(doc):
    p = doc.sections[0].footer.paragraphs[0]
    p.alignment = TENGAH
    r = p.add_run("Halaman ")
    r.font.size = Pt(9)
    r2 = p.add_run()
    r2.font.size = Pt(9)
    for tipe, teks in (("begin", None), (None, "PAGE"), ("end", None)):
        if tipe:
            f = OxmlElement("w:fldChar")
            f.set(qn("w:fldCharType"), tipe)
            r2._r.append(f)
        else:
            it = OxmlElement("w:instrText")
            it.set(qn("xml:space"), "preserve")
            it.text = teks
            r2._r.append(it)


def _teks_biasa(doc, teks, tebal_awal="", indent=None):
    p = doc.add_paragraph()
    if indent:
        p.paragraph_format.left_indent = Cm(indent)
    if tebal_awal:
        p.add_run(tebal_awal).bold = True
    p.add_run(teks)
    return p


# ------------------------------------------------------------------ dokumen
def buat_rps(d: dict) -> bytes:
    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)
    sec.orientation = WD_ORIENT.LANDSCAPE
    sec.page_width, sec.page_height = sec.page_height, sec.page_width
    sec.left_margin = sec.right_margin = sec.top_margin = sec.bottom_margin = Cm(2)
    _siapkan_gaya(doc)
    _nomor_halaman(doc)

    # kop
    for i, (teks, ukuran) in enumerate([(d["kementerian"], 13), (d["universitas"], 14), (f"Program Studi {d['prodi']}", 13)]):
        p = doc.add_paragraph()
        p.alignment = TENGAH
        p.paragraph_format.space_after = Pt(0)
        r = p.add_run(teks.upper())
        r.bold, r.font.size = True, Pt(ukuran)
    judul = doc.add_paragraph()
    judul.alignment = TENGAH
    judul.paragraph_format.space_before, judul.paragraph_format.space_after = Pt(6), Pt(10)
    jr = judul.add_run("RENCANA PEMBELAJARAN SEMESTER")
    jr.bold, jr.font.size = True, Pt(13)
    _garis_bawah(judul)

    # identitas mata kuliah
    t = _tabel(doc, 5, [6.5, LEBAR - 6.5])
    _gabung(t.cell(0, 0), t.cell(0, 1), "IDENTITAS MATA KULIAH", tebal=True, rata=TENGAH, tengah=True)
    _warna(t.cell(0, 0))
    for i, (k, v) in enumerate([("Program Studi", d["prodi"]), ("Jenis Mata Kuliah", d["jenis"]),
                                ("Kode / Nama Mata Kuliah", f"{d['kode']} / {d['nama']}"),
                                ("Dosen Pengajar", d.get("dosen", ""))], start=1):
        _isi(t.cell(i, 0), k, tebal=True)
        _isi(t.cell(i, 1), v)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)

    # pengesahan
    t = _tabel(doc, 3, [LEBAR / 3] * 3)
    for j, jab in enumerate(["Koordinator Mata Kuliah", "Gugus Kendali Mutu Program Studi", "Ketua Program Studi"]):
        _isi(t.cell(0, j), jab, tebal=True, rata=TENGAH, tengah=True)
        _warna(t.cell(0, j))
        _isi(t.cell(2, j), "(" + " " * 40 + ")", rata=TENGAH, tengah=True)
    t.rows[1].height = Cm(2.2)
    for r_ in t.rows:
        _baris_tanda(r_)

    # capaian pembelajaran
    doc.add_heading("CAPAIAN PEMBELAJARAN", level=1)
    doc.add_heading("Deskripsi Mata Kuliah", level=2)
    doc.add_paragraph(d.get("deskripsi_mk", "") or "")
    if d.get("sdgs"):
        doc.add_heading("Sustainable Development Goals (SDGs) yang Didukung", level=2)
        t = _tabel(doc, 1 + len(d["sdgs"]), [2.0, LEBAR - 2.0])
        for j, judul_kolom in enumerate(["No", "Deskripsi SDGs"]):
            _isi(t.cell(0, j), judul_kolom, tebal=True, rata=TENGAH, tengah=True)
            _warna(t.cell(0, j))
        _baris_tanda(t.rows[0], header=True)
        for i, (nomor, deskripsi) in enumerate(d["sdgs"], start=1):
            _isi(t.cell(i, 0), str(nomor), rata=TENGAH)
            _isi(t.cell(i, 1), deskripsi)
            _baris_tanda(t.rows[i])
    doc.add_heading("Capaian Pembelajaran Lulusan (CPL) Program Studi", level=2)
    if d["cpl"]:
        t = _tabel(doc, 1 + len(d["cpl"]), [3.0, LEBAR - 3.0 - 4.5, 4.5])
        for j, judul_kolom in enumerate(["CPL", "Deskripsi", "Didukung mata kuliah ini"]):
            _isi(t.cell(0, j), judul_kolom, tebal=True, rata=TENGAH, tengah=True)
            _warna(t.cell(0, j))
        _baris_tanda(t.rows[0], header=True)
        for i, (kode, desk, didukung) in enumerate(d["cpl"], start=1):
            _isi(t.cell(i, 0), kode, tebal=True)
            _isi(t.cell(i, 1), desk, tebal=didukung)
            _isi(t.cell(i, 2), CENTANG if didukung else "", rata=TENGAH, tengah=True)
            _baris_tanda(t.rows[i])
    doc.add_heading("Capaian Pembelajaran Mata Kuliah (CPMK) dan Sub-CPMK", level=2)
    for c in d["cpmk"]:
        p = _teks_biasa(doc, c["deskripsi"], tebal_awal=f"{c['kode']}: ")
        p.paragraph_format.keep_with_next = bool(c["sub"])
        for s in c["sub"]:
            _teks_biasa(doc, s["deskripsi"], tebal_awal=f"{s['kode']}: ", indent=1.2)

    # matriks CPL
    doc.add_heading("Matriks CPL", level=2)
    kol = d["matriks"]["cpl"]
    if kol:
        w_cpl = min(2.4, (LEBAR - 8.0) / len(kol))
        baris = d["matriks"]["baris"]
        t = _tabel(doc, 2 + len(baris), [8.0] + [w_cpl] * len(kol))
        _gabung(t.cell(0, 0), t.cell(1, 0), "CPMK / Sub-CPMK", tebal=True, rata=TENGAH, tengah=True)
        _gabung(t.cell(0, 1), t.cell(0, len(kol)), "CPL", tebal=True, rata=TENGAH, tengah=True)
        for j, k in enumerate(kol, start=1):
            _isi(t.cell(1, j), k, tebal=True, rata=TENGAH, tengah=True, ukuran=9)
        for i in range(2):
            for j in range(len(kol) + 1):
                _warna(t.cell(i, j))
            _baris_tanda(t.rows[i], header=True)
        for i, b in enumerate(baris, start=2):
            sub = b["level"] == 1
            _isi(t.cell(i, 0), b["kode"], tebal=not sub, indent=0.8 if sub else None)
            for j, k in enumerate(kol, start=1):
                _isi(t.cell(i, j), CENTANG if k in b["centang"] else "", rata=TENGAH, tengah=True)
            _baris_tanda(t.rows[i])

    # komponen penilaian (belum dinormalisasi)
    doc.add_heading("KOMPONEN PENILAIAN", level=1)
    sub = d["penilaian"]["sub"]
    if sub:
        w_sub = min(3.2, (LEBAR - 6.0) / len(sub))
        t = _tabel(doc, 2 + len(d["penilaian"]["baris"]), [6.0] + [w_sub] * len(sub))
        _isi(t.cell(0, 0), "Komponen Penilaian (%)", tebal=True, rata=TENGAH, tengah=True)
        for j, k in enumerate(sub, start=1):
            _isi(t.cell(0, j), k, tebal=True, rata=TENGAH, tengah=True, ukuran=9)
        for j in range(len(sub) + 1):
            _warna(t.cell(0, j))
        _baris_tanda(t.rows[0], header=True)
        totals = [Decimal(0)] * len(sub)
        for i, (label, nilai) in enumerate(d["penilaian"]["baris"], start=1):
            _isi(t.cell(i, 0), label)
            for j, v in enumerate(nilai, start=1):
                _isi(t.cell(i, j), _persen(v), rata=TENGAH, tengah=True)
                totals[j - 1] += Decimal(v or 0)
            _baris_tanda(t.rows[i])
        n = len(d["penilaian"]["baris"]) + 1
        _isi(t.cell(n, 0), "Total", tebal=True)
        for j, v in enumerate(totals, start=1):
            _isi(t.cell(n, j), _persen(v), tebal=True, rata=TENGAH, tengah=True)
        _baris_tanda(t.rows[n])
    else:
        doc.add_paragraph("Belum ada rencana asesmen.")

    # rencana pembelajaran mingguan
    doc.add_heading("RENCANA PEMBELAJARAN MINGGUAN", level=1)
    lebar = [1.5, 4.4, 3.6, 5.0, 2.6, 2.6, 6.0]
    t = _tabel(doc, 2 + len(d["mingguan"]), lebar)
    _gabung(t.cell(0, 0), t.cell(1, 0), "Pekan", tebal=True, rata=TENGAH, tengah=True)
    _gabung(t.cell(0, 1), t.cell(1, 1), "Sub-CPMK", tebal=True, rata=TENGAH, tengah=True)
    _gabung(t.cell(0, 2), t.cell(0, 3), "Penilaian", tebal=True, rata=TENGAH, tengah=True)
    _gabung(t.cell(0, 4), t.cell(0, 5), "Bentuk dan Metode Pembelajaran", tebal=True, rata=TENGAH, tengah=True)
    _gabung(t.cell(0, 6), t.cell(1, 6), "Materi Pembelajaran", tebal=True, rata=TENGAH, tengah=True)
    for j, k in ((2, "Indikator"), (3, "Kriteria dan Teknik"), (4, "Luring"), (5, "Daring")):
        _isi(t.cell(1, j), k, tebal=True, rata=TENGAH, tengah=True)
    for i in range(2):
        for j in range(7):
            _warna(t.cell(i, j))
        _baris_tanda(t.rows[i], header=True)
    for i, m in enumerate(d["mingguan"], start=2):
        _isi(t.cell(i, 0), str(m["pekan"]), rata=TENGAH)
        _isi(t.cell(i, 1), m["sub"])
        _isi(t.cell(i, 2), m.get("indikator", ""))
        _isi(t.cell(i, 3), m["teknik"])
        _isi(t.cell(i, 4), m.get("metode_luring", ""))
        _isi(t.cell(i, 5), m.get("aktivitas_daring", ""))
        _isi(t.cell(i, 6), m["materi"])
        _baris_tanda(t.rows[i])

    # bagian yang diisi manual
    for judul_ in ("REFERENSI UTAMA", "CONTOH SOAL"):
        doc.add_heading(judul_, level=1)
        for _ in range(3):
            doc.add_paragraph()

    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()
