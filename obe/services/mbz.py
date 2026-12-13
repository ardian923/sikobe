"""Pembuat berkas cadangan Moodle (.mbz) berisi kerangka mata kuliah untuk Eldiru (Moodle 4.5).

Murni Python (stdlib dan python-docx untuk berkas RPS kosong), tanpa Django. Struktur mengikuti berkas
contoh `templateKelas.mbz`: kerangka statis ada di folder `mbz_dasar/` (sudah dibersihkan dari data
pengguna), sedangkan bagian dinamis disusun di sini.

Isi hasil ekspor
  General  : Page "Deskripsi Mata Kuliah", Page "Capaian Pembelajaran" (CPMK > Sub-CPMK > judul materi),
             File "Rencana Pembelajaran Semester (RPS)" (berkas kosong), Teks dan Media "Kontak Dosen".
  Topik 1..n (per pertemuan): Teks dan Media "Jurnal Perkuliahan" (tabel) dan "Pokok Bahasan" (kosong).
  Pertemuan UTS dan UAS: kop soal ujian pada ringkasan topik, dan Teks dan Media "Keterangan Sub-CPMK".

Masukan (dict biasa):
  kode, nama, deskripsi, fakultas, kop {kementerian, universitas, alamat, kontak},
  cpmk: [{kode, deskripsi, sub: [{kode, deskripsi, materi: [judul, ...]}]}],
  pertemuan: [{nomor, materi, sub: (kode, deskripsi) atau None}]
"""
from __future__ import annotations

import hashlib
import html
import io
import re
import tarfile
import time
import uuid
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from xml.sax.saxutils import escape as _x

DASAR = Path(__file__).parent / "mbz_dasar"
HEADER = '<?xml version="1.0" encoding="UTF-8"?>\n'
NULL = "$@NULL@$"
LOGO = "Logo-UNSOED.png"
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

# id buatan; Moodle memberi id baru saat dipulihkan, jadi cukup konsisten di dalam berkas
ID_KURSUS, CTX_KURSUS = 1, 100
ID_BAGIAN, ID_MODUL, ID_INSTANS, ID_KONTEKS, ID_BERKAS = 1000, 2000, 3000, 4000, 5000


def _h(s: str) -> str:
    return html.escape(s or "", quote=False)


def nomor_ujian(n: int) -> Tuple[int, int]:
    """(nomor pertemuan UTS, nomor pertemuan UAS). 16 pertemuan: 8 dan 16. Jumlah lain: tengah dan terakhir."""
    if n < 3:
        return 0, 0
    return (8 if n >= 16 else n // 2), n


# ---------------------------------------------------------------- isi HTML
def html_deskripsi(teks: str) -> str:
    paragraf = [p.strip() for p in (teks or "").split("\n") if p.strip()]
    return "".join(f"<p>{_h(p)}</p>" for p in paragraf) or "<p></p>"


def html_capaian(cpmk: List[dict]) -> str:
    out = []
    for c in cpmk:
        out.append(f"<p><strong>{_h(c['kode'])}</strong> : {_h(c['deskripsi'])}</p>")
        if c["sub"]:
            out.append("<ul>")
            for s in c["sub"]:
                materi = "".join(f"<li>{_h(m)}</li>" for m in s["materi"])
                out.append(f"<li><strong>{_h(s['kode'])}</strong> : {_h(s['deskripsi'])}"
                           + (f"<ul>{materi}</ul>" if materi else "") + "</li>")
            out.append("</ul>")
    return "".join(out) or "<p></p>"


def html_jurnal() -> str:
    baris = ["Nama Pengajar", "Hari/Tanggal", "Waktu", "Metode Perkuliahan", "Kehadiran Mahasiswa"]
    isi = "".join(f'<tr><td style="width: 28%;">{b}</td><td style="width: 2%;">:</td><td style="width: 70%;"></td></tr>' for b in baris)
    return f'<p><strong>Jurnal Perkuliahan</strong></p><table style="width: 100%;"><tbody>{isi}</tbody></table><p></p>'


def html_kop_ujian(d: dict, jenis: str) -> str:
    kop = d["kop"]
    fak = (d.get("fakultas") or "").strip()
    fakultas = (fak if fak.lower().startswith("fakultas") else f"Fakultas {fak}").upper() if fak else "FAKULTAS ....."
    judul = "SOAL UJIAN TENGAH SEMESTER" if jenis == "uts" else "SOAL UJIAN AKHIR SEMESTER"
    baris = [("MATA KULIAH (KODE)", f"{d['nama']} ({d['kode']})"), ("KELAS", "...."), ("HARI/TANGGAL", "......"),
             ("W A K T U", "....."), ("RUANG", "Offline (tertera pada jadwal)"), ("SIFAT UJIAN", "Catatan Tertutup"),
             ("JUMLAH PESERTA", "... mahasiswa"), ("DOSEN PEMBUAT SOAL", "......")]
    rows = "".join(f'<tr><td style="width: 28%;">{_h(k)}</td><td style="width: 1%;">:</td><td style="width: 71%;">{_h(v)}</td></tr>'
                   for k, v in baris)
    garis = "border-top: none; border-bottom: 4.5pt double #000000; border-left: none; border-right: none; padding: 0mm;"
    return (
        '<table style="text-align: center; width: 100%;" cellspacing="1" cellpadding="6"><tbody><tr valign="top">'
        f'<td style="{garis} width: 20%;"><p style="text-align: center;"><img class="img-fluid" src="@@PLUGINFILE@@/{LOGO}" '
        'alt="logo" width="155" height="156"></p></td>'
        f'<td style="{garis} width: 80%;"><p style="margin-bottom: 0mm; text-align: center;">{_h(kop["kementerian"])}<br>'
        f'<strong>{_h(kop["universitas"])}</strong><br><strong>{_h(fakultas)}</strong><br>{_h(kop["alamat"])}<br>'
        f'{_h(kop["kontak"])}</p></td></tr></tbody></table>'
        f'<p></p><p><strong>{judul} .... TAHUN AKADEMIK .....</strong></p>'
        f'<table style="width: 76%;"><tbody>{rows}</tbody></table><p></p>')


def html_keterangan_ujian(sub: List[Tuple[str, str]]) -> str:
    daftar = "".join(f"<p>{_h(k)}. {_h(d)}</p>" for k, d in sub)
    return f"<p>Ujian ini dilaksanakan sebagai asesmen untuk :</p>{daftar or '<p></p>'}"


# ------------------------------------------------------------ berkas XML
def _inforef(file_ids: List[int]) -> str:
    if not file_ids:
        return HEADER + "<inforef>\n</inforef>\n"
    isi = "".join(f"<file>\n      <id>{i}</id>\n    </file>\n    " for i in file_ids)
    return HEADER + f"<inforef>\n  <fileref>\n    {isi}</fileref>\n</inforef>\n"


def _berkas_modul(jenis: str, m: dict, ts: int) -> Dict[str, str]:
    mid, ins, ctx, sid, no = m["moduleid"], m["instance"], m["context"], m["sectionid"], m["sectionnumber"]
    nama, intro = _x(m["nama"]), _x(m["intro"])
    f = {
        "calendar.xml": HEADER + "<events>\n</events>\n",
        "comments.xml": HEADER + "<comments>\n</comments>\n",
        "competencies.xml": HEADER + "<course_module_competencies>\n  <competencies>\n  </competencies>\n</course_module_competencies>\n",
        "completion.xml": HEADER + "<completions>\n  <completionviews>\n  </completionviews>\n</completions>\n",
        "filters.xml": HEADER + "<filters>\n  <filter_actives>\n  </filter_actives>\n  <filter_configs>\n  </filter_configs>\n</filters>\n",
        "grade_history.xml": HEADER + "<grade_history>\n  <grade_grades>\n  </grade_grades>\n</grade_history>\n",
        "grades.xml": HEADER + "<activity_gradebook>\n  <grade_items>\n  </grade_items>\n  <grade_letters>\n  </grade_letters>\n</activity_gradebook>\n",
        "roles.xml": HEADER + "<roles>\n  <role_overrides>\n  </role_overrides>\n  <role_assignments>\n  </role_assignments>\n</roles>\n",
        "xapistate.xml": HEADER + "<states>\n</states>\n",
        "inforef.xml": _inforef(m.get("file_ids", [])),
        "module.xml": HEADER + (
            f'<module id="{mid}" version="2024100700">\n  <modulename>{jenis}</modulename>\n  <sectionid>{sid}</sectionid>\n'
            f'  <sectionnumber>{no}</sectionnumber>\n  <idnumber></idnumber>\n  <added>{ts}</added>\n  <score>0</score>\n'
            '  <indent>0</indent>\n  <visible>1</visible>\n  <visibleoncoursepage>1</visibleoncoursepage>\n  <visibleold>1</visibleold>\n'
            '  <groupmode>0</groupmode>\n  <groupingid>0</groupingid>\n'
            f'  <completion>{1 if jenis == "page" else 0}</completion>\n  <completiongradeitemnumber>{NULL}</completiongradeitemnumber>\n'
            '  <completionpassgrade>0</completionpassgrade>\n  <completionview>0</completionview>\n  <completionexpected>0</completionexpected>\n'
            f'  <availability>{NULL}</availability>\n  <showdescription>1</showdescription>\n  <downloadcontent>1</downloadcontent>\n'
            '  <lang></lang>\n  <tags>\n  </tags>\n</module>\n'),
    }
    kepala = f'<activity id="{ins}" moduleid="{mid}" modulename="{jenis}" contextid="{ctx}">\n'
    if jenis == "label":
        f["label.xml"] = HEADER + (kepala + f'  <label id="{ins}">\n    <name>{nama}</name>\n    <intro>{intro}</intro>\n'
                                   f'    <introformat>1</introformat>\n    <timemodified>{ts}</timemodified>\n  </label>\n</activity>\n')
    elif jenis == "page":
        f["page.xml"] = HEADER + (kepala + f'  <page id="{ins}">\n    <name>{nama}</name>\n    <intro>{intro}</intro>\n    <introformat>1</introformat>\n'
                                  f'    <content>{intro}</content>\n    <contentformat>1</contentformat>\n    <legacyfiles>0</legacyfiles>\n'
                                  f'    <legacyfileslast>{NULL}</legacyfileslast>\n    <display>5</display>\n'
                                  '    <displayoptions>a:3:{s:12:"printheading";s:1:"1";s:10:"printintro";s:1:"0";s:17:"printlastmodified";s:1:"1";}</displayoptions>\n'
                                  f'    <revision>1</revision>\n    <timemodified>{ts}</timemodified>\n  </page>\n</activity>\n')
    else:  # resource
        f["resource.xml"] = HEADER + (kepala + f'  <resource id="{ins}">\n    <name>{nama}</name>\n    <intro>{intro}</intro>\n    <introformat>1</introformat>\n'
                                      f'    <tobemigrated>0</tobemigrated>\n    <legacyfiles>0</legacyfiles>\n    <legacyfileslast>{NULL}</legacyfileslast>\n'
                                      '    <display>0</display>\n    <displayoptions>a:2:{s:10:"printintro";i:1;s:8:"showtype";i:1;}</displayoptions>\n'
                                      f'    <filterfiles>0</filterfiles>\n    <revision>1</revision>\n    <timemodified>{ts}</timemodified>\n  </resource>\n</activity>\n')
    return f


def _rekam_berkas(fid, hash_, ctx, comp, area, itemid, nama, ukuran, mime, ts) -> str:
    return (f'  <file id="{fid}">\n    <contenthash>{hash_}</contenthash>\n    <contextid>{ctx}</contextid>\n'
            f'    <component>{comp}</component>\n    <filearea>{area}</filearea>\n    <itemid>{itemid}</itemid>\n'
            f'    <filepath>/</filepath>\n    <filename>{_x(nama)}</filename>\n    <userid>{NULL}</userid>\n'
            f'    <filesize>{ukuran}</filesize>\n    <mimetype>{mime or NULL}</mimetype>\n    <status>0</status>\n'
            f'    <timecreated>{ts}</timecreated>\n    <timemodified>{ts}</timemodified>\n    <source>{NULL}</source>\n'
            f'    <author>{NULL}</author>\n    <license>{NULL}</license>\n    <sortorder>0</sortorder>\n'
            f'    <repositorytype>{NULL}</repositorytype>\n    <repositoryid>{NULL}</repositoryid>\n    <reference>{NULL}</reference>\n  </file>\n')


def _docx_kosong() -> bytes:
    from docx import Document
    buf = io.BytesIO()
    Document().save(buf)
    return buf.getvalue()


# ------------------------------------------------------------------ utama
def buat_mbz(d: dict) -> bytes:
    ts = int(time.time())
    pertemuan = sorted(d["pertemuan"], key=lambda p: p["nomor"])
    n = len(pertemuan)
    uts, uas = nomor_ujian(n)
    berkas: Dict[str, bytes] = {}
    blob: Dict[str, bytes] = {}

    # ---- rancang bagian dan modul
    modul_id = iter(range(ID_MODUL, ID_MODUL + 10000))
    bagian: List[dict] = []

    def modul(jenis, nama, intro, no_bagian, **extra):
        k = next(modul_id)
        return {"jenis": jenis, "moduleid": k, "instance": ID_INSTANS + (k - ID_MODUL), "context": ID_KONTEKS + (k - ID_MODUL),
                "nama": nama, "intro": intro, "sectionnumber": no_bagian, **extra}

    bagian.append({"nomor": 0, "nama": None, "ringkasan": "", "modul": [
        modul("page", "Deskripsi Mata Kuliah", html_deskripsi(d["deskripsi"]), 0),
        modul("page", "Capaian Pembelajaran", html_capaian(d["cpmk"]), 0),
        modul("resource", "Rencana Pembelajaran Semester (RPS)", "<p>Silahkan pelajari Rencana Pembelajaran Semester berikut</p>", 0),
        modul("label", "Kontak Dosen", "<p><strong>Kontak Dosen</strong></p>", 0)]})

    def sub_ujian(dari, sampai):
        lihat, hasil = set(), []
        for p in pertemuan:
            if dari <= p["nomor"] <= sampai and p["sub"] and tuple(p["sub"]) not in lihat:
                lihat.add(tuple(p["sub"]))
                hasil.append(tuple(p["sub"]))
        return hasil

    for p in pertemuan:
        no = p["nomor"]
        if no in (uts, uas) and no:
            jenis = "uts" if no == uts else "uas"
            nama = f"{no}. " + ("Ujian Tengah Semester" if jenis == "uts" else "Ujian Akhir Semester")
            subs = sub_ujian(1, uts) if jenis == "uts" else sub_ujian(uts + 1, n)
            bagian.append({"nomor": no, "nama": nama, "ringkasan": html_kop_ujian(d, jenis), "logo": True, "modul": [
                modul("label", "Keterangan Sub-CPMK", html_keterangan_ujian(subs), no)]})
        else:
            bagian.append({"nomor": no, "nama": f"{no}. {p['materi']}", "ringkasan": "", "modul": [
                modul("label", "Jurnal Perkuliahan", html_jurnal(), no),
                modul("label", "Pokok Bahasan", "<p><strong>Pokok Bahasan</strong></p><p></p>", no)]})

    # ---- berkas (files.xml)
    rekam, fid = [], iter(range(ID_BERKAS, ID_BERKAS + 1000))
    logo = (DASAR / "logo-unsoed.png").read_bytes()
    h_logo, h_kosong = hashlib.sha1(logo).hexdigest(), hashlib.sha1(b"").hexdigest()
    blob[h_logo] = logo
    for b_ in bagian:
        b_["id"] = ID_BAGIAN + b_["nomor"]
        if b_.get("logo"):
            a, z = next(fid), next(fid)
            rekam.append(_rekam_berkas(a, h_logo, CTX_KURSUS, "course", "section", b_["id"], LOGO, len(logo), "image/png", ts))
            rekam.append(_rekam_berkas(z, h_kosong, CTX_KURSUS, "course", "section", b_["id"], ".", 0, None, ts))
            b_["file_ids"] = [a, z]
        for m in b_["modul"]:
            m["sectionid"] = b_["id"]
            if m["jenis"] == "resource":
                kosong = _docx_kosong()
                hk = hashlib.sha1(kosong).hexdigest()
                blob[hk] = kosong
                a, z = next(fid), next(fid)
                rekam.append(_rekam_berkas(a, hk, m["context"], "mod_resource", "content", 0, "RPS.docx", len(kosong), DOCX_MIME, ts))
                rekam.append(_rekam_berkas(z, h_kosong, m["context"], "mod_resource", "content", 0, ".", 0, None, ts))
                m["file_ids"] = [a, z]
    berkas["files.xml"] = (HEADER + "<files>\n" + "".join(rekam) + "</files>\n").encode()
    for h, isi in blob.items():
        berkas[f"files/{h[:2]}/{h}"] = isi

    # ---- bagian dan modul
    daftar_modul, daftar_bagian, setelan = [], [], []
    for b_ in bagian:
        sid = b_["id"]
        urutan = ",".join(str(m["moduleid"]) for m in b_["modul"])
        ringkasan = _x(b_["ringkasan"])
        berkas[f"sections/section_{sid}/section.xml"] = (HEADER + (
            f'<section id="{sid}">\n  <number>{b_["nomor"]}</number>\n  <name>{_x(b_["nama"]) if b_["nama"] else NULL}</name>\n'
            f'  <summary>{ringkasan}</summary>\n  <summaryformat>1</summaryformat>\n  <sequence>{urutan}</sequence>\n  <visible>1</visible>\n'
            f'  <availabilityjson>{NULL}</availabilityjson>\n  <component>{NULL}</component>\n  <itemid>{NULL}</itemid>\n'
            f'  <timemodified>{ts}</timemodified>\n</section>\n')).encode()
        berkas[f"sections/section_{sid}/inforef.xml"] = _inforef(b_.get("file_ids", [])).encode()
        daftar_bagian.append(f"    <section>\n      <sectionid>{sid}</sectionid>\n      <title>{_x(b_['nama']) if b_['nama'] else b_['nomor']}</title>\n"
                             f"      <directory>sections/section_{sid}</directory>\n      <parentcmid></parentcmid>\n      <modname></modname>\n    </section>\n")
        setelan += [f"    <setting>\n      <level>section</level>\n      <section>section_{sid}</section>\n      <name>section_{sid}_included</name>\n      <value>1</value>\n    </setting>\n",
                    f"    <setting>\n      <level>section</level>\n      <section>section_{sid}</section>\n      <name>section_{sid}_userinfo</name>\n      <value>0</value>\n    </setting>\n"]
        for m in b_["modul"]:
            j, k = m["jenis"], m["moduleid"]
            for nama_f, isi in _berkas_modul(j, m, ts).items():
                berkas[f"activities/{j}_{k}/{nama_f}"] = isi.encode()
            daftar_modul.append(f"    <activity>\n      <moduleid>{k}</moduleid>\n      <sectionid>{sid}</sectionid>\n      <modulename>{j}</modulename>\n"
                                f"      <title>{_x(m['nama'])}</title>\n      <directory>activities/{j}_{k}</directory>\n      <insubsection></insubsection>\n    </activity>\n")
            setelan += [f"    <setting>\n      <level>activity</level>\n      <activity>{j}_{k}</activity>\n      <name>{j}_{k}_included</name>\n      <value>1</value>\n    </setting>\n",
                        f"    <setting>\n      <level>activity</level>\n      <activity>{j}_{k}</activity>\n      <name>{j}_{k}_userinfo</name>\n      <value>0</value>\n    </setting>\n"]

    # ---- course.xml dan moodle_backup.xml
    nama_mbz = f"RPS-{re.sub(r'[^A-Za-z0-9_.-]+', '_', d['kode'])}.mbz"
    c = (DASAR / "course" / "course.xml").read_text(encoding="utf8")
    c = re.sub(r'<course id="\d+" contextid="\d+">', f'<course id="{ID_KURSUS}" contextid="{CTX_KURSUS}">', c)
    for tag, nilai in (("shortname", _x(d["kode"])), ("fullname", _x(d["nama"])), ("startdate", ts), ("enddate", 0),
                       ("timecreated", ts), ("timemodified", ts)):
        c = re.sub(rf"<{tag}>.*?</{tag}>", f"<{tag}>{nilai}</{tag}>", c, count=1, flags=re.S)
    berkas["course/course.xml"] = c.encode("utf8")
    for p in DASAR.rglob("*"):
        rel = p.relative_to(DASAR).as_posix()
        if p.is_file() and rel not in berkas and rel not in ("logo-unsoed.png", "course/course.xml"):
            berkas[rel] = p.read_bytes()

    root = dict(users=0, anonymize=0, role_assignments=0, activities=1, blocks=1, files=1, filters=1, comments=1, badges=1,
                calendarevents=1, userscompletion=0, logs=0, grade_histories=0, questionbank=1, groups=1, competencies=1,
                customfield=1, contentbankcontent=1, xapistate=1, legacyfiles=1)
    s_root = f"    <setting>\n      <level>root</level>\n      <name>filename</name>\n      <value>{nama_mbz}</value>\n    </setting>\n" + "".join(
        f"    <setting>\n      <level>root</level>\n      <name>{k}</name>\n      <value>{v}</value>\n    </setting>\n" for k, v in root.items())
    berkas["moodle_backup.xml"] = (HEADER + (
        "<moodle_backup>\n  <information>\n"
        f"    <name>{nama_mbz}</name>\n    <moodle_version>2024100702.01</moodle_version>\n    <moodle_release>4.5.2+ (Build: 20250214)</moodle_release>\n"
        f"    <backup_version>2024100700</backup_version>\n    <backup_release>4.5</backup_release>\n    <backup_date>{ts}</backup_date>\n"
        "    <mnet_remoteusers>0</mnet_remoteusers>\n    <include_files>1</include_files>\n    <include_file_references_to_external_content>0</include_file_references_to_external_content>\n"
        f"    <original_wwwroot>https://moodle.example</original_wwwroot>\n    <original_site_identifier_hash>{hashlib.sha1(b'sikobe').hexdigest()}</original_site_identifier_hash>\n"
        f"    <original_course_id>{ID_KURSUS}</original_course_id>\n    <original_course_format>topics</original_course_format>\n"
        f"    <original_course_fullname>{_x(d['nama'])}</original_course_fullname>\n    <original_course_shortname>{_x(d['kode'])}</original_course_shortname>\n"
        f"    <original_course_startdate>{ts}</original_course_startdate>\n    <original_course_enddate>0</original_course_enddate>\n"
        f"    <original_course_contextid>{CTX_KURSUS}</original_course_contextid>\n    <original_system_contextid>1</original_system_contextid>\n"
        f"    <details>\n      <detail backup_id=\"{uuid.uuid4().hex}\">\n        <type>course</type>\n        <format>moodle2</format>\n        <interactive>1</interactive>\n"
        "        <mode>70</mode>\n        <execution>2</execution>\n        <executiontime>0</executiontime>\n      </detail>\n    </details>\n"
        "    <contents>\n      <activities>\n" + "".join(daftar_modul)
        + "      </activities>\n      <sections>\n" + "".join(daftar_bagian)
        + f"      </sections>\n      <course>\n        <courseid>{ID_KURSUS}</courseid>\n        <title>{_x(d['kode'])}</title>\n        <directory>course</directory>\n      </course>\n"
        "    </contents>\n    <settings>\n" + s_root + "".join(setelan) + "    </settings>\n  </information>\n</moodle_backup>\n")).encode("utf8")

    # ---- kemas sebagai tar.gz (USTAR, tanpa indeks arsip)
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz", format=tarfile.USTAR_FORMAT) as tar:
        dirs = set()
        for path in berkas:
            parts = path.split("/")[:-1]
            for i in range(1, len(parts) + 1):
                dirs.add("/".join(parts[:i]))
        for dname in sorted(dirs):
            ti = tarfile.TarInfo(dname)
            ti.type, ti.mode, ti.mtime = tarfile.DIRTYPE, 0o755, ts
            tar.addfile(ti)
        for path, isi in berkas.items():
            ti = tarfile.TarInfo(path)
            ti.size, ti.mode, ti.mtime = len(isi), 0o644, ts
            tar.addfile(ti, io.BytesIO(isi))
    return buf.getvalue()
