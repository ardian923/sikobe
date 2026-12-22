"""Data dan pembuat lembar soal UTS/UAS berdasarkan matriks penilaian RPS."""
from decimal import Decimal
from io import BytesIO
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt
from . import bobot, hitung


def data_soal(mk, jenis):
    subs, objek = hitung.muat_sub(mk)
    bs = bobot.bobot_sub_terhadap_mk(subs, hitung._rps(mk).mata_kuliah.sks)
    normal = bobot.normalisasi_asesmen(subs, bs)
    rows = []
    for s in subs:
        if s.persen.get(jenis, 0) > 0:
            obj = objek[s.kode]
            rows.append({'label': obj.label, 'deskripsi': obj.deskripsi, 'cpl': obj.cpl.kode,
                         'bobot': normal[(s.kode, jenis)]})
    return rows, sum((r['bobot'] for r in rows), Decimal(0))


def buat_docx(mk, jenis, periode, jumlah, rows):
    doc = Document()
    sec = doc.sections[0]
    sec.top_margin = sec.bottom_margin = Cm(2)
    sec.left_margin = sec.right_margin = Cm(2.3)
    normal = doc.styles['Normal']; normal.font.name = 'Times New Roman'; normal.font.size = Pt(11)
    prodi = mk.kurikulum.prodi
    def tengah(text, bold=False):
        p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(2); p.add_run(text).bold = bold
    tengah(('FAKULTAS ' + prodi.nama_fakultas).upper() if prodi.nama_fakultas and not prodi.nama_fakultas.upper().startswith('FAKULTAS') else (prodi.nama_fakultas or 'FAKULTAS ................................').upper(), True)
    tengah(('PROGRAM STUDI ' + prodi.nama).upper())
    tengah(('UJIAN TENGAH SEMESTER' if jenis == 'uts' else 'UJIAN AKHIR SEMESTER') + ' · PERIODE ' + (periode or '................'), True)
    doc.add_paragraph(f'Mata kuliah : {mk.kode} {mk.nama} ({mk.sks} SKS)\nDosen : ........................................\nHari / tanggal : ................................  Waktu: ................')
    doc.add_paragraph('Sub-CPMK yang diujikan', style='Heading 2')
    table = doc.add_table(rows=1, cols=3); table.style = 'Table Grid'
    for c,t in zip(table.rows[0].cells,['Sub-CPMK','CPL','Kemampuan yang diujikan']): c.text=t
    for row in rows:
        for c,t in zip(table.add_row().cells,[row['label'],row['cpl'],row['deskripsi']]): c.text=t
    if not rows:
        table.add_row().cells[0].text = 'Tidak ada Sub-CPMK dengan persentase ujian > 0.'
    doc.add_paragraph('Soal', style='Heading 2')
    for row in rows:
        p = doc.add_paragraph(); p.paragraph_format.keep_with_next = True
        p.add_run(row['label']).bold = True
        for i in range(1,jumlah+1):
            p=doc.add_paragraph(); p.paragraph_format.keep_with_next=True
            p.add_run(f'Soal {i}').bold=True
            for _ in range(3): doc.add_paragraph('........................................................................................................')
    out=BytesIO(); doc.save(out); return out.getvalue()
