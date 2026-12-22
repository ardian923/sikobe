"""Menyusun data RPS dari database untuk `rps_docx.buat_rps`, dan memeriksa kelengkapannya."""
from django.conf import settings
from django.db.models import F

from ..models import JenisAsesmen, PertemuanAsesmen
from . import hitung, rps_docx


def masalah_unduh(mk):
    """Hal yang menghalangi unduhan RPS (kosong bila semua pertemuan sudah diisi)."""
    rps = hitung._rps(mk)
    pertemuan = list(rps.pertemuan.order_by("nomor"))
    if not pertemuan:
        return ["Belum ada pertemuan."]
    masalah = []
    tanpa_sub = [str(p.nomor) for p in pertemuan if not p.sub_cpmk_id or p.sub_cpmk.cpmk.rps_id != rps.pk]
    if tanpa_sub:
        masalah.append("pertemuan belum dipetakan ke Sub-CPMK: " + ", ".join(tanpa_sub))
    tanpa_materi = [str(p.nomor) for p in pertemuan if not p.materi.strip()]
    if tanpa_materi:
        masalah.append("materi belum diisi pada pertemuan: " + ", ".join(tanpa_materi))
    return masalah


def data_rps(mk):
    rps = hitung._rps(mk)
    mk = rps.mata_kuliah
    k = mk.kurikulum
    subs, objek = hitung.muat_sub(rps)
    cpl_semua = list(k.cpl.select_related("sdgs").order_by("kode"))
    didukung = {objek[s.kode].cpl.kode for s in subs}
    # SDGs unik dari CPL yang didukung mata kuliah ini, urut nomor
    unik = {c.sdgs_id: c.sdgs for c in cpl_semua if c.kode in didukung and c.sdgs_id}
    sdgs = [(g.nomor, g.deskripsi) for g in sorted(unik.values(), key=lambda g: (str(type(g.nomor)), g.nomor))]

    cpmk, baris_matriks = [], []
    for c in rps.cpmk.order_by("kode"):
        sub_c = [objek[s.kode] for s in subs if s.cpmk == c.kode]
        cpmk.append({"kode": c.kode, "deskripsi": c.deskripsi,
                     "sub": [{"kode": s.kode, "deskripsi": s.deskripsi} for s in sub_c]})
        baris_matriks.append({"kode": c.kode, "level": 0, "centang": {s.cpl.kode for s in sub_c}})
        baris_matriks += [{"kode": s.kode, "level": 1, "centang": {s.cpl.kode}} for s in sub_c]

    tanda = {}
    for t in PertemuanAsesmen.objects.filter(pertemuan__rps=rps, asesmen__sub_cpmk_id=F("pertemuan__sub_cpmk_id")).select_related("asesmen"):
        tanda.setdefault(t.pertemuan_id, set()).add(t.asesmen.jenis)
    mingguan = [{"pekan": p.nomor,
                 "sub": objek[str(p.sub_cpmk_id)].label if str(p.sub_cpmk_id) in objek else "",
                 "indikator": p.indikator,
                 "teknik": p.kriteria_teknik or rps_docx.teknik_penilaian(tanda.get(p.pk, ()), p.materi),
                 "metode_luring": p.metode_luring,
                 "aktivitas_daring": p.aktivitas_daring,
                 "materi": p.materi}
                for p in rps.pertemuan.order_by("nomor")]

    return {
        "kementerian": settings.NAMA_KEMENTERIAN, "universitas": settings.NAMA_UNIVERSITAS,
        "prodi": k.prodi.nama, "jenis": mk.get_jenis_display(), "kode": mk.kode, "nama": mk.nama, "dosen": "",
        "sdgs": sdgs, "cpl": [(c.kode, c.deskripsi, c.kode in didukung) for c in cpl_semua], "deskripsi_mk": rps.deskripsi, "cpmk": cpmk,
        "matriks": {"cpl": [c.kode for c in cpl_semua], "baris": baris_matriks},
        "penilaian": {"sub": [objek[s.kode].kode for s in subs],
                      "baris": [(label, [s.persen.get(jenis) for s in subs]) for jenis, label in JenisAsesmen.choices]},
        "mingguan": mingguan,
    }


def data_mbz(mk):
    """Data untuk `mbz.buat_mbz` (ekspor kerangka mata kuliah ke Eldiru)."""
    from collections import defaultdict
    rps = hitung._rps(mk)
    mk = rps.mata_kuliah
    subs, objek = hitung.muat_sub(rps)
    pertemuan = list(rps.pertemuan.order_by("nomor"))
    materi = defaultdict(list)
    for p in pertemuan:
        if p.sub_cpmk_id:
            materi[p.sub_cpmk_id].append(p.materi)
    cpmk = []
    for c in rps.cpmk.order_by("kode"):
        sub_c = [objek[s.kode] for s in subs if s.cpmk == c.kode]
        cpmk.append({"kode": c.kode, "deskripsi": c.deskripsi,
                     "sub": [{"kode": s.kode, "deskripsi": s.deskripsi, "materi": materi[s.pk]} for s in sub_c]})

    def sub_pertemuan(p):
        s = objek.get(str(p.sub_cpmk_id)) if p.sub_cpmk_id else None
        return (s.kode, s.deskripsi) if s else None

    return {"kode": mk.kode, "nama": mk.nama, "deskripsi": rps.deskripsi, "fakultas": mk.kurikulum.prodi.nama_fakultas,
            "kop": dict(settings.KOP_UJIAN), "cpmk": cpmk,
            "pertemuan": [{"nomor": p.nomor, "materi": p.materi, "sub": sub_pertemuan(p)} for p in pertemuan]}
