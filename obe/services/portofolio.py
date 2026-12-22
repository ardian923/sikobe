"""Portofolio kelas berbasis templat Word."""
from collections import Counter
from decimal import Decimal, ROUND_HALF_UP
from io import BytesIO
from pathlib import Path
from statistics import mean, median, pstdev

from docx import Document
from docx.shared import Inches
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.enum.section import WD_ORIENT, WD_SECTION
from . import hitung

D = Decimal
TEMPLATE = Path(__file__).with_name('portofolio_template.docx')
HURUF = ('A', 'AB', 'B', 'BC', 'C', 'CD', 'D', 'E')

def nilai_huruf(nilai):
    # Nilai ditampilkan dan diklasifikasi dengan ketelitian dua desimal.
    n = D(nilai).quantize(D('.01'), rounding=ROUND_HALF_UP)
    for batas, huruf in ((80,'A'),(75,'AB'),(70,'B'),(65,'BC'),(60,'C'),(56,'CD'),(46,'D')):
        if n >= batas:
            return huruf
    return 'E'

def fmt(x):
    return '–' if x is None else f'{x:.2f}'.replace('.', ',')

def settext(p, text):
    if p.runs:
        p.runs[0].text = text
        for r in p.runs[1:]: r.text = ''
    else: p.add_run(text)

def table_rows(table, headings, rows):
    # Hapus baris contoh dan buat ulang tanpa mengubah kerangka luar dokumen.
    for row in list(table.rows): table._tbl.remove(row._tr)
    grid = table._tbl.tblGrid
    for col in list(grid): grid.remove(col)
    for _ in headings:
        col = OxmlElement('w:gridCol'); col.set(qn('w:w'), str(max(400, 9000 // len(headings)))); grid.append(col)
    for values in [headings] + rows:
        row = table.add_row()
        for cell, value in zip(row.cells, values): cell.text = str(value)

def add_chart(cell, kind, labels, values, threshold=None, xlabel=None, ylabel=None):
    import matplotlib
    matplotlib.use('Agg')
    from matplotlib import pyplot as plt
    fig, ax = plt.subplots(figsize=(6.1, 2.6), layout='tight')
    if not labels or not values or (kind == 'pie' and not sum(values)):
        ax.text(.5, .5, 'Belum ada data', ha='center', va='center', transform=ax.transAxes); ax.axis('off')
    elif kind == 'pie': ax.pie(values, labels=labels, autopct='%1.1f%%')
    else:
        ax.bar(labels, values, color='#4472c4')
        if threshold is not None: ax.axhline(float(threshold), color='red', linestyle='--', label=f'Ambang {threshold}'); ax.legend()
        ax.tick_params(axis='x', rotation=35, labelsize=7)
        if xlabel: ax.set_xlabel(xlabel)
        if ylabel: ax.set_ylabel(ylabel)
        if kind == 'percent': ax.set_ylim(0, 100)
    stream = BytesIO(); fig.savefig(stream, format='png', dpi=130); plt.close(fig); stream.seek(0)
    cell.text = ''; cell.paragraphs[0].add_run().add_picture(stream, width=Inches(5.6))

def graph_below(table, kind, labels, values, threshold=None, xlabel=None, ylabel=None):
    # Tabel grafis terpisah ditempatkan persis sesudah tabel rekap terkait.
    document = table._parent
    t = document.add_table(rows=1, cols=1, width=Inches(6))
    table._tbl.addnext(t._tbl)
    add_chart(t.cell(0, 0), kind, labels, values, threshold, xlabel, ylabel)

def ringkas(values, ambang):
    if not values: return ['–'] * 6
    if ambang is None: tercapai = belum = 'Belum ditetapkan'
    else:
        n = sum(x >= ambang for x in values); total = len(values)
        tercapai = f'{n} ({100*n/total:.2f}%)'; belum = f'{total-n} ({100*(total-n)/total:.2f}%)'
    return [fmt(mean(values)), fmt(min(values)), fmt(median(values)), fmt(max(values)), tercapai, belum]

def buat(kelas):
    mk = kelas.rps.mata_kuliah; prodi = mk.kurikulum.prodi
    hs = hitung.hitung_kelas(kelas); subs, objek = hitung.muat_sub(kelas.rps)
    skor = hitung.skor_per_pendaftaran(h.pendaftaran.pk for h in hs)
    asesmen = [a for s in subs for a in objek[s.kode].asesmen.all()]
    # CPMK yang tidak mempunyai pertemuan tidak memiliki nilai terhitung.
    cpmk = sorted({s.cpmk for s in subs})
    def nilai_cpmk(h, kode):
        ss = [s for s in subs if s.cpmk == kode and s.pertemuan]
        return sum((h.nilai_sub[s.kode]*s.pertemuan for s in ss), D(0)) / sum(s.pertemuan for s in ss) if ss else None
    doc = Document(TEMPLATE); paras = doc.paragraphs; tables = doc.tables
    settext(paras[1], f'Mata Kuliah  : {mk.nama} ({mk.kode})')
    settext(paras[2], f'Program Studi : {prodi.nama}')
    # Tetap pertahankan fakultas/dosen sebagaimana templat.
    def find(prefix): return next(p for p in paras if p.text.startswith(prefix))
    def replace(prefix, text): settext(find(prefix), text)
    rows=[]
    for i,h in enumerate(hs,1):
        m=h.pendaftaran.mahasiswa; scores=skor.get(h.pendaftaran.pk,{})
        rows.append([i,m.nim]+[fmt(scores.get(a.pk)) for a in asesmen]+[fmt(h.nilai_mk),nilai_huruf(h.nilai_mk)])
    headings=['No.','NIM']+[f'{a.sub_cpmk.label} / {a.get_jenis_display()}' for a in asesmen]+['Nilai akhir','Huruf']
    table_rows(tables[1], headings, rows)
    # Section properties on a paragraph define the section *ending* at that paragraph.
    # Insert independent breaks immediately before the rekap heading and before analysis 2.
    import copy
    sect = doc.sections[0]._sectPr
    def section_break_before(paragraph, landscape):
        p = OxmlElement('w:p'); ppr = OxmlElement('w:pPr')
        section = copy.deepcopy(sect)
        pg = section.find(qn('w:pgSz'))
        width, height = int(pg.get(qn('w:w'))), int(pg.get(qn('w:h')))
        pg.set(qn('w:w'), str(max(width,height) if landscape else min(width,height)))
        pg.set(qn('w:h'), str(min(width,height) if landscape else max(width,height)))
        if landscape: pg.set(qn('w:orient'), 'landscape')
        elif pg.get(qn('w:orient')) is not None: del pg.attrib[qn('w:orient')]
        typ = section.find(qn('w:type'))
        if typ is None:
            typ = OxmlElement('w:type'); section.insert(0,typ)
        typ.set(qn('w:val'),'nextPage')
        ppr.append(section); p.append(ppr); paragraph._p.addprevious(p)
    section_break_before(find('1. Rekapitulasi Hasil Penilaian Mahasiswa'), False)
    section_break_before(find('2. Analisis Deskriptif Nilai Mata Kuliah'), True)
    replace('Rekapitulasi lengkap dapat', 'Skor asesmen yang belum diisi ditampilkan sebagai –; sesuai perhitungan aplikasi, skor yang belum diisi dihitung sebagai 0. Nilai akhir dibulatkan dua desimal untuk nilai huruf dan kelulusan.')
    vals=[h.nilai_mk for h in hs]; lulus=sum(nilai_huruf(v) != 'E' for v in vals); n=len(vals)
    pairs=[('Jumlah mahasiswa',n,'Nilai tertinggi',fmt(max(vals) if vals else None)),('Rata-rata',fmt(mean(vals) if vals else None),'Nilai terendah',fmt(min(vals) if vals else None)),('Median',fmt(median(vals) if vals else None),'Standar deviasi populasi',fmt(pstdev(vals) if vals else None)),('Jumlah lulus',lulus,'Persentase lulus',f'{100*lulus/n:.2f}%' if n else '–'),('Jumlah tidak lulus',n-lulus,'Persentase tidak lulus',f'{100*(n-lulus)/n:.2f}%' if n else '–')]
    table_rows(tables[2], ['Indikator','Hasil','Indikator','Hasil'], pairs)
    replace('Ambang kelulusan mata kuliah:', 'Ambang kelulusan mata kuliah: 46,00 (setelah pembulatan dua desimal).')
    counts=Counter(nilai_huruf(v) for v in vals)
    table_rows(tables[3], ['Nilai huruf']+list(HURUF), [['Jumlah']+[counts[k] for k in HURUF],['Persentase']+[f'{100*counts[k]/n:.2f}%' if n else '–' for k in HURUF]])
    graph_below(tables[3], 'pie', list(HURUF), [counts[k] for k in HURUF])
    bins=[0]*10
    for v in vals: bins[min(int(v // 10),9)] += 1
    add_chart(tables[4].cell(0,0), 'bar', [f'{i*10}–{i*10+9}' if i<9 else '90–100' for i in range(10)], bins, xlabel='Rentang Nilai Angka', ylabel='Jumlah Mahasiswa')
    cplkeys=sorted({k for h in hs for k in h.nilai_cpl})
    cpldata={k:[h.nilai_cpl[k] for h in hs if h.nilai_cpl.get(k) is not None] for k in cplkeys}
    cpmkdata={k:[v for h in hs if (v:=nilai_cpmk(h,k)) is not None] for k in cpmk}
    subdata={objek[s.kode].label:[h.nilai_sub[s.kode] for h in hs] for s in subs}
    head=['Kode','Rata-rata','Min.','Median','Maks.','Tercapai (n/%)','Belum (n/%)']
    for table, data, ambang in ((tables[5],cpldata,prodi.ambang_cpl),(tables[6],cpmkdata,D(56)),(tables[7],subdata,prodi.ambang_sub_cpmk)):
        table_rows(table,head,[[k]+ringkas(v,ambang) for k,v in data.items()]); graph_below(table,'bar',list(data),[float(mean(v)) if v else 0 for v in data.values()],ambang, xlabel='Kode Capaian Pembelajaran', ylabel='Rata-rata Nilai')
    ambangparas=[p for p in paras if p.text.startswith('Ambang ketercapaian individu:')]
    for p, a in zip(ambangparas,[fmt(prodi.ambang_cpl),'56,00',fmt(prodi.ambang_sub_cpmk)]):
        settext(p, f'Ambang ketercapaian individu: {a} | Target ketuntasan kelas: '+('75%' if p is ambangparas[1] else 'belum ditetapkan'))
    labels=[]; achieved=[]; missing=[]
    for data, ambang in ((cpldata,prodi.ambang_cpl),(cpmkdata,D(56)),(subdata,prodi.ambang_sub_cpmk)):
        for k,v in data.items():
            if v: labels.append(k); achieved.append(100*sum(x>=ambang for x in v)/len(v)); missing.append(100-achieved[-1])
    # Stacked plot untuk setiap capaian dengan ambangnya masing-masing.
    import matplotlib; matplotlib.use('Agg')
    from matplotlib import pyplot as plt
    fig,ax=plt.subplots(figsize=(6.1,2.6),layout='tight')
    if labels:
        ax.bar(labels,achieved,label='Tercapai'); ax.bar(labels,missing,bottom=achieved,label='Belum tercapai'); ax.set_xlabel('Kode Capaian Pembelajaran'); ax.set_ylabel('Persentase Mahasiswa (%)'); ax.legend(); ax.set_ylim(0,100); ax.tick_params(axis='x',rotation=35,labelsize=7)
    else: ax.text(.5,.5,'Belum ada data',ha='center',transform=ax.transAxes); ax.axis('off')
    out=BytesIO(); fig.savefig(out,format='png',dpi=130); plt.close(fig); out.seek(0); cell=tables[8].cell(0,0); cell.text=''; cell.paragraphs[0].add_run().add_picture(out,width=Inches(5.6))
    belum_per_mhs = []
    heat_rows = []
    for h in hs:
        scores = [nilai_cpmk(h,k) for k in cpmk]
        unknown = not scores or any(v is None for v in scores)
        missing_count = None if unknown else sum(v < D(56) for v in scores)
        belum_per_mhs.append(missing_count)
        heat_rows.append([h.pendaftaran.mahasiswa.nim]+[fmt(v) for v in scores]+[missing_count if missing_count is not None else '–'])
    table_rows(tables[9],['NIM']+cpmk+['Jumlah CPMK belum tercapai'],heat_rows)
    for row,h in zip(tables[9].rows[1:], hs):
        for cell,k in zip(row.cells[1:],cpmk):
            v = nilai_cpmk(h,k)
            if v is not None:
                shd = OxmlElement('w:shd'); shd.set(qn('w:fill'), 'C6EFCE' if v >= D(56) else 'FFC7CE'); cell._tc.get_or_add_tcPr().append(shd)
    dist = Counter(v for v in belum_per_mhs if v is not None)
    keys = sorted(dist)
    add_chart(tables[10].cell(0,0),'bar',[str(k) for k in keys],[dist[k] for k in keys], xlabel='Jumlah CPMK Belum Tercapai', ylabel='Jumlah Mahasiswa')
    if any(v is None for v in belum_per_mhs): tables[10].cell(0,0).add_paragraph('Mahasiswa dengan CPMK tanpa nilai tidak disertakan.')
    matrix = [[0,0,0],[0,0,0]]
    for h, missing_count in zip(hs,belum_per_mhs):
        i = 0 if nilai_huruf(h.nilai_mk) != 'E' else 1
        j = 2 if missing_count is None else (0 if missing_count == 0 else 1)
        matrix[i][j] += 1
    table_rows(tables[11],['Status kelulusan MK','Seluruh CPMK tercapai','Ada CPMK belum tercapai','Belum dapat ditentukan','Total'],[['Lulus']+matrix[0]+[sum(matrix[0])],['Tidak lulus']+matrix[1]+[sum(matrix[1])],['Total']+[sum(row[j] for row in matrix) for j in range(3)]+[n]])
    replace('Gunakan penanda warna pada tabel', 'Hijau: tercapai (≥ 56); merah: belum tercapai (< 56); tanda –: belum dapat dihitung.')
    replace('Persentase ketuntasan =', 'Persentase ketuntasan = jumlah mahasiswa dengan nilai mencapai ambang dibagi jumlah mahasiswa yang dinilai × 100%. Target ketuntasan CPMK kelas adalah 75%.')
    output=BytesIO(); doc.save(output); return output.getvalue()
