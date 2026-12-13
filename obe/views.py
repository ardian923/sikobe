"""Tampilan tahap 1-3: kurikulum dan CPL, daftar mata kuliah, tab CPL MK, CPMK, dan Sub-CPMK.

Pola HTMX: tombol Tambah/Ubah memuat form ke #form-area. Bila form valid, respons berisi
#form-area kosong (menutup form) plus tabel baru yang menimpa #tabel lewat hx-swap-oob."""
import hashlib
from collections import defaultdict
from decimal import Decimal

from django.contrib import messages
from django.db import transaction
from django.db.models import Count, ProtectedError
from django.http import HttpResponse
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils.safestring import mark_safe
from django.utils.text import get_valid_filename
from django.views.decorators.http import require_POST

from . import forms
from .models import (AIConfiguration, CPL, CPMK, Asesmen, JenisAsesmen, Kelas, Kurikulum, Mahasiswa, MataKuliah, Nilai,
                     Pendaftaran, Pertemuan, PertemuanAsesmen, Prodi, RencanaCPLMK, SubCPMK)
from .services import bobot, excel, excel_nilai, grafik, hitung, matriks, mbz, rps, rps_docx, portofolio, soal_ujian
from .services.angkatan import tahun_angkatan

KOSONG = '<div id="form-area"></div>'
EXCEL = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def kosong(request):
    return HttpResponse(KOSONG)


def _htmx_form(request, form, action, judul, tabel_html):
    if request.method == "POST" and form.is_valid():
        form.save()
        return HttpResponse(KOSONG + tabel_html())
    return render(request, "obe/partials/_form.html", {"form": form, "action": action, "judul": judul})


# ============================================================ kurikulum & CPL
def index(request):
    if request.method == "POST":
        form = forms.KurikulumForm(request.POST)
        if form.is_valid():
            k = form.save()
            messages.success(request, f"{k.nama} dibuat.")
            return redirect("obe:kurikulum", pk=k.pk)
    else:
        form = forms.KurikulumForm()
    prodi = Prodi.objects.prefetch_related("kurikulum")
    return render(request, "obe/kurikulum/index.html", {"form": form, "prodi": prodi})


def _cpl_ctx(k, oob=False, galat=None):
    return {"kurikulum": k, "oob": oob, "galat": galat,
            "daftar": k.cpl.select_related("sdgs").annotate(jml_mk=Count("rencana")).order_by("kode")}


def kurikulum_detail(request, pk):
    k = get_object_or_404(Kurikulum.objects.select_related("prodi"), pk=pk)
    cpl = list(k.cpl.order_by("kode"))
    baris = []
    for m in k.mata_kuliah.prefetch_related("rencana_cpl").order_by("kode"):
        ids = {r.cpl_id for r in m.rencana_cpl.all()}
        baris.append({"mk": m, "tanda": [c.pk in ids for c in cpl]})
    total_sks = [sum(b["mk"].sks for b in baris if b["tanda"][i]) for i in range(len(cpl))]
    ctx = _cpl_ctx(k)
    ctx.update({"cpl": cpl, "baris": baris, "total_sks": total_sks})
    return render(request, "obe/kurikulum/detail.html", ctx)


def cpl_form(request, pk=None, kurikulum_id=None):
    if pk:
        obj = get_object_or_404(CPL, pk=pk)
        k, action, judul = obj.kurikulum, reverse("obe:cpl_ubah", args=[pk]), "Ubah CPL"
    else:
        k = get_object_or_404(Kurikulum, pk=kurikulum_id)
        obj, action, judul = CPL(kurikulum=k), reverse("obe:cpl_tambah", args=[k.pk]), "Tambah CPL"
    form = forms.CPLForm(request.POST or None, instance=obj)
    return _htmx_form(request, form, action, judul,
                      lambda: render_to_string("obe/kurikulum/_cpl_tabel.html", _cpl_ctx(k, oob=True), request))


@require_POST
def cpl_hapus(request, pk):
    c = get_object_or_404(CPL, pk=pk)
    k, galat = c.kurikulum, None
    try:
        c.delete()
    except ProtectedError:
        galat = f"{c.kode} masih dipakai CPMK atau Sub-CPMK. Ubah pemetaannya dulu."
    return render(request, "obe/kurikulum/_cpl_tabel.html", _cpl_ctx(k, galat=galat))


# ============================================================== mata kuliah
def mk_daftar(request, pk):
    k = get_object_or_404(Kurikulum.objects.select_related("prodi"), pk=pk)
    daftar = (k.mata_kuliah.prefetch_related("rencana_cpl__cpl")
              .annotate(jml_sub=Count("cpmk__sub_cpmk", distinct=True)).order_by("kode"))
    return render(request, "obe/kurikulum/mk_daftar.html", {"kurikulum": k, "daftar": daftar})


def mk_template(request, pk):
    k = get_object_or_404(Kurikulum, pk=pk)
    kode_cpl = [c.kode for c in k.cpl.order_by("kode")]
    data = [(m.kode, m.nama, m.sks, m.get_jenis_display(), {r.cpl.kode for r in m.rencana_cpl.all()})
            for m in k.mata_kuliah.prefetch_related("rencana_cpl__cpl").order_by("kode")]
    resp = HttpResponse(excel.buat_template(kode_cpl, data), content_type=EXCEL)
    resp["Content-Disposition"] = f'attachment; filename="mata-kuliah-kurikulum-{k.tahun_mulai}.xlsx"'
    return resp


@require_POST
def mk_unggah(request, pk):
    k = get_object_or_404(Kurikulum, pk=pk)
    balik = redirect("obe:kurikulum", pk=k.pk)
    berkas = request.FILES.get("berkas")
    if not berkas:
        messages.error(request, "Pilih berkas Excel dulu.")
        return balik
    cpl_by_kode = {c.kode: c for c in k.cpl.all()}
    baris, galat = excel.baca_template(berkas, list(cpl_by_kode))
    if galat:
        for g in galat[:10]:
            messages.error(request, g)
        messages.error(request, "Tidak ada data yang disimpan. Perbaiki berkas lalu unggah ulang.")
        return balik
    ditahan = []
    with transaction.atomic():
        for b in baris:
            mk, _ = MataKuliah.objects.update_or_create(
                kurikulum=k, kode=b["kode"], defaults={"nama": b["nama"], "sks": b["sks"], "jenis": b["jenis"]})
            ada = {r.cpl.kode: r for r in mk.rencana_cpl.select_related("cpl")}
            for kode in b["cpl"] - set(ada):
                RencanaCPLMK.objects.create(cpl=cpl_by_kode[kode], mata_kuliah=mk)
            for kode in set(ada) - b["cpl"]:
                if (CPMK.objects.filter(mata_kuliah=mk, cpl=ada[kode].cpl).exists() or
                        SubCPMK.objects.filter(cpmk__mata_kuliah=mk, cpl=ada[kode].cpl).exists()):
                    ditahan.append(f"{mk.kode}: {kode}")  # rencana masih dipakai
                else:
                    ada[kode].delete()
    messages.success(request, f"{len(baris)} mata kuliah diproses.")
    if ditahan:
        messages.warning(request, "Rencana CPL dipertahankan karena masih dipakai CPMK atau Sub-CPMK: " + ", ".join(ditahan) + ".")
    return balik


# ================================================================ RPS (tab)
TAB = [("cpl", "CPL MK", "obe:rps_cpl"), ("cpmk", "CPMK", "obe:rps_cpmk"), ("sub", "Sub-CPMK", "obe:rps_sub"),
       ("penilaian", "Komponen Penilaian", "obe:rps_penilaian"), ("pertemuan", "Pertemuan", "obe:rps_pertemuan"),
       ("soal", "Soal Ujian", "obe:rps_soal"),
       ("nilai", "Nilai", "obe:kelas_daftar"), ("hasil", "Hasil", "obe:rps_hasil")]
SEGERA = []


def _rps(request, mk, aktif, template, ctx):
    ctx.update({"mk": mk, "aktif": aktif, "segera": SEGERA,
                "tabs": [(k, nama, reverse(u, args=[mk.pk]) if u else None) for k, nama, u in TAB]})
    return render(request, template, ctx)


def _bobot(mk):
    subs, objek = hitung.muat_sub(mk)
    try:
        return subs, objek, bobot.bobot_sub_terhadap_mk(subs, mk.sks), bobot.bobot_cpmk_terhadap_mk(subs, mk.sks)
    except ValueError:  # belum ada pertemuan: bobot belum bisa dihitung
        return subs, objek, None, None


def _mk(pk):
    return get_object_or_404(MataKuliah.objects.select_related("kurikulum__prodi"), pk=pk)


def rps_cpl(request, pk):
    mk = _mk(pk)
    if request.method == "POST":
        form = forms.DeskripsiMKForm(request.POST, instance=mk)
        if form.is_valid():
            form.save()
            messages.success(request, "Deskripsi mata kuliah disimpan.")
            return redirect("obe:rps_cpl", pk=mk.pk)
    else:
        form = forms.DeskripsiMKForm(instance=mk)
    subs = defaultdict(list)
    for s in SubCPMK.objects.filter(cpmk__mata_kuliah=mk).annotate(n=Count("pertemuan")).order_by("kode"):
        subs[s.cpl_id].append(s)
    baris = [{"cpl": r.cpl, "subs": subs[r.cpl_id], "pertemuan": sum(s.n for s in subs[r.cpl_id])}
             for r in mk.rencana_cpl.select_related("cpl").order_by("cpl__kode")]
    return _rps(request, mk, "cpl", "obe/rps/cpl.html", {"baris": baris, "form": form})


def _cpmk_ctx(mk, oob=False, galat=None):
    subs, _, _, bc = _bobot(mk)
    baris = []
    for c in mk.cpmk.select_related("cpl").order_by("kode"):
        ss = [s for s in subs if s.cpmk == c.kode]
        baris.append({"obj": c, "konflik": c.sub_cpmk.exclude(cpl_id=c.cpl_id).exists() if c.cpl_id else c.sub_cpmk.exists(), "jml_sub": len(ss),
                      "pertemuan": sum(s.pertemuan for s in ss), "bobot": bc.get(c.kode) if bc else None})
    return {"mk": mk, "baris": baris, "total_pertemuan": sum(s.pertemuan for s in subs), "oob": oob, "galat": galat}


def rps_cpmk(request, pk):
    from .ai_views import tersedia
    mk = _mk(pk)
    ctx = _cpmk_ctx(mk)
    ctx["ai_rencana_kosong"] = tersedia(mk)
    return _rps(request, mk, "cpmk", "obe/rps/cpmk.html", ctx)


def cpmk_form(request, pk=None, mk_id=None):
    if pk:
        obj = get_object_or_404(CPMK, pk=pk)
        mk, action, judul = obj.mata_kuliah, reverse("obe:cpmk_ubah", args=[pk]), "Ubah CPMK"
    else:
        mk = get_object_or_404(MataKuliah, pk=mk_id)
        obj, action, judul = CPMK(mata_kuliah=mk), reverse("obe:cpmk_tambah", args=[mk.pk]), "Tambah CPMK"
    form = forms.CPMKForm(request.POST or None, instance=obj)
    return _htmx_form(request, form, action, judul,
                      lambda: render_to_string("obe/rps/_cpmk_tabel.html", _cpmk_ctx(mk, oob=True), request))


@require_POST
def cpmk_hapus(request, pk):
    c = get_object_or_404(CPMK, pk=pk)
    mk = c.mata_kuliah
    c.delete()  # Sub-CPMK dan asesmen di bawahnya ikut terhapus
    return render(request, "obe/rps/_cpmk_tabel.html", _cpmk_ctx(mk))


def _sub_ctx(mk, oob=False, galat=None):
    subs, objek, bs, _ = _bobot(mk)
    baris = [{"obj": objek[s.kode], "pertemuan": s.pertemuan, "beban": mk.sks * s.pertemuan,
              "bobot": bs.get(s.kode) if bs else None} for s in subs]
    return {"mk": mk, "baris": baris, "total_pertemuan": sum(s.pertemuan for s in subs), "oob": oob,
            "galat": galat, "ada_cpmk": mk.cpmk.exists(), "ada_rencana": mk.rencana_cpl.exists()}


def rps_sub(request, pk):
    mk = _mk(pk)
    return _rps(request, mk, "sub", "obe/rps/sub.html", _sub_ctx(mk))


def sub_form(request, pk=None, mk_id=None):
    if pk:
        obj = get_object_or_404(SubCPMK.objects.select_related("cpmk__mata_kuliah"), pk=pk)
        mk, action, judul = obj.cpmk.mata_kuliah, reverse("obe:sub_ubah", args=[pk]), "Ubah Sub-CPMK"
    else:
        mk = get_object_or_404(MataKuliah, pk=mk_id)
        obj, action, judul = SubCPMK(), reverse("obe:sub_tambah", args=[mk.pk]), "Tambah Sub-CPMK"
    form = forms.SubCPMKForm(request.POST or None, instance=obj, mk=mk)
    return _htmx_form(request, form, action, judul,
                      lambda: render_to_string("obe/rps/_sub_tabel.html", _sub_ctx(mk, oob=True), request))


@require_POST
def sub_hapus(request, pk):
    s = get_object_or_404(SubCPMK.objects.select_related("cpmk__mata_kuliah"), pk=pk)
    mk = s.cpmk.mata_kuliah
    s.delete()  # pertemuan yang terpetakan menjadi 'belum dipetakan'
    return render(request, "obe/rps/_sub_tabel.html", _sub_ctx(mk))


# ======================================================== Komponen Penilaian
def _fmt(d):
    """Decimal -> teks tanpa nol di belakang koma; 0 atau kosong -> ''."""
    if d in (None, ""):
        return ""
    d = bobot.D(d)
    return "" if d == 0 else format(d.normalize(), "f")


def _penilaian_ctx(mk, isian=None, galat=None):
    subs, objek, bs, _ = _bobot(mk)
    awal = {s.kode: {a.jenis: a.persen_dalam_sub for a in objek[s.kode].asesmen.all()} for s in subs}
    baris = []
    for jenis, label in JenisAsesmen.choices:
        sel = []
        for s in subs:
            nama = f"p_{s.kode}_{jenis}"
            nilai = isian.get(nama, "") if isian is not None else _fmt(awal[s.kode].get(jenis))
            sel.append({"nama": nama, "kunci": s.kode, "nilai": nilai, "sub": objek[s.kode].kode})
        baris.append({"label": label, "sel": sel})
    kolom = [{"obj": objek[s.kode], "kunci": s.kode, "bobot": bs.get(s.kode) if bs else None,
              "galat": (galat or {}).get(s.kode, [])} for s in subs]
    norm = None
    if bs:
        n = bobot.normalisasi_asesmen(subs, bs)
        norm = {"bobot": [bs[s.kode] for s in subs],
                "baris": [{"label": label, "sel": [n.get((s.kode, jenis)) for s in subs],
                           "total": sum((n.get((s.kode, jenis), 0) for s in subs), bobot.D(0))}
                          for jenis, label in JenisAsesmen.choices]}
    return {"kolom": kolom, "baris": baris, "norm": norm}


def _simpan_matriks(objek, bersih):
    """Simpan matriks. Mengembalikan daftar penghalang (kosong bila sukses); tidak menyimpan apa pun bila ada."""
    blok = []
    with transaction.atomic():
        for kunci, isi in bersih.items():
            sub = objek[kunci]
            for jenis, a in {a.jenis: a for a in sub.asesmen.all()}.items():
                if jenis not in isi:
                    if Nilai.objects.filter(asesmen=a).exists():
                        blok.append(f"{sub.kode}: {a.get_jenis_display()} sudah punya nilai, hapus nilainya dulu.")
                    else:
                        a.delete()
            for jenis, v in isi.items():
                Asesmen.objects.update_or_create(sub_cpmk=sub, jenis=jenis, defaults={"persen_dalam_sub": v})
        if blok:
            transaction.set_rollback(True)
    return blok


def rps_penilaian(request, pk):
    mk = _mk(pk)
    if request.method == "POST":
        _, objek = hitung.muat_sub(mk)
        bersih, galat = matriks.baca_matriks(request.POST, list(objek))
        if not galat:
            blok = _simpan_matriks(objek, bersih)
            if not blok:
                messages.success(request, "Rencana asesmen disimpan.")
                return redirect("obe:rps_penilaian", pk=mk.pk)
            for b in blok:
                messages.error(request, b)
        ctx = _penilaian_ctx(mk, isian=request.POST, galat=galat)
        return _rps(request, mk, "penilaian", "obe/rps/penilaian.html", ctx)
    return _rps(request, mk, "penilaian", "obe/rps/penilaian.html", _penilaian_ctx(mk))


# ================================================================ Pertemuan
def _pastikan_pertemuan(mk, jumlah=16):
    if not mk.pertemuan.exists():
        Pertemuan.objects.bulk_create([Pertemuan(mata_kuliah=mk, nomor=n) for n in range(1, jumlah + 1)])


def _baris_data(p, objek, tanda):
    sub = objek.get(str(p.sub_cpmk_id)) if p.sub_cpmk_id else None
    ada = {a.jenis for a in sub.asesmen.all()} if sub else set()
    return {"p": p, "cpl": sub.cpl.kode if sub else None,
            "sel": [{"jenis": j, "ada": j in ada, "centang": j in tanda.get(p.pk, set())}
                    for j, _ in JenisAsesmen.choices]}


def _tanda(mk, **filter_tambahan):
    tanda = defaultdict(set)
    for t in PertemuanAsesmen.objects.filter(pertemuan__mata_kuliah=mk, **filter_tambahan).select_related("asesmen"):
        tanda[t.pertemuan_id].add(t.asesmen.jenis)
    return tanda


def rps_pertemuan(request, pk):
    mk = _mk(pk)
    _pastikan_pertemuan(mk)
    subs, objek = hitung.muat_sub(mk)
    tanda = _tanda(mk)
    ai_login = request.user.is_authenticated
    ai_key = ai_login and AIConfiguration.objects.filter(user=request.user).exclude(encrypted_api_key="").exists()
    ctx = {"ai_login": ai_login, "ai_key": ai_key,
           "baris": [_baris_data(p, objek, tanda) for p in mk.pertemuan.order_by("nomor")],
           "pilihan_sub": [objek[s.kode] for s in subs], "jumlah": mk.pertemuan.count(),
           "jenis_pendek": ["Aktif", "Proyek", "Tugas", "Kuis", "UTS", "UAS"]}
    return _rps(request, mk, "pertemuan", "obe/rps/pertemuan.html", ctx)


@require_POST
def pertemuan_simpan(request, pk):
    """Simpan satu baris pertemuan (dipicu HTMX saat nilai berubah) dan kembalikan baris yang diperbarui."""
    p = get_object_or_404(Pertemuan.objects.select_related("mata_kuliah"), pk=pk)
    mk = p.mata_kuliah
    p.materi = request.POST.get("materi", "").strip()[:255]
    sub = None
    if request.POST.get("sub"):
        sub = SubCPMK.objects.filter(pk=request.POST["sub"], cpmk__mata_kuliah=mk).first()
    berubah = (sub.pk if sub else None) != p.sub_cpmk_id
    p.sub_cpmk = sub
    p.save()
    if sub is None or berubah:
        p.tanda_asesmen.all().delete()  # asesmen milik Sub-CPMK lama tidak berlaku lagi
    else:
        asesmen = {a.jenis: a for a in sub.asesmen.all()}
        diminta = [asesmen[j] for j in set(request.POST.getlist("tanda")) if j in asesmen]
        p.tanda_asesmen.exclude(asesmen__in=diminta).delete()
        for a in diminta:
            PertemuanAsesmen.objects.get_or_create(pertemuan=p, asesmen=a)
    subs, objek = hitung.muat_sub(mk)
    html = render_to_string("obe/rps/_pertemuan_baris.html",
                            {"b": _baris_data(p, objek, _tanda(mk, pertemuan=p)),
                             "pilihan_sub": [objek[s.kode] for s in subs]}, request)
    resp = HttpResponse(html)
    resp["HX-Trigger"] = "pertemuan-diubah"  # memicu pembaruan ringkasan
    return resp


def pertemuan_ringkasan(request, pk):
    mk = _mk(pk)
    subs, objek, bs, _ = _bobot(mk)
    return render(request, "obe/rps/_pertemuan_ringkasan.html", {
        "kendala": rps.masalah_unduh(mk), "mk": mk, "total": mk.pertemuan.count(), "terpetakan": mk.pertemuan.filter(sub_cpmk__isnull=False).count(),
        "baris": [{"obj": objek[s.kode], "pertemuan": s.pertemuan, "bobot": bs.get(s.kode) if bs else None} for s in subs],
        "masalah": hitung.masalah_rps(mk)})


@require_POST
def pertemuan_atur(request, pk):
    mk = _mk(pk)
    try:
        n = int(request.POST.get("jumlah", ""))
        if not 1 <= n <= 40:
            raise ValueError
    except ValueError:
        messages.error(request, "Jumlah pertemuan harus angka 1 sampai 40.")
        return redirect("obe:rps_pertemuan", pk=mk.pk)
    ada = mk.pertemuan.count()
    if n > ada:
        Pertemuan.objects.bulk_create([Pertemuan(mata_kuliah=mk, nomor=i) for i in range(ada + 1, n + 1)])
    elif n < ada:
        mk.pertemuan.filter(nomor__gt=n).delete()
        messages.warning(request, f"Pertemuan nomor {n + 1} ke atas dihapus.")
    return redirect("obe:rps_pertemuan", pk=mk.pk)


# ============================================================ Kelas dan nilai
def _kelas(pk):
    return get_object_or_404(Kelas.objects.select_related("mata_kuliah__kurikulum__prodi"), pk=pk)


def _kolom_asesmen(mk):
    """Kolom nilai: tiap asesmen pada tiap Sub-CPMK (urutan Sub-CPMK, lalu jenis asesmen)."""
    subs, objek = hitung.muat_sub(mk)
    urut = {j: i for i, j in enumerate(bobot.JENIS_ASESMEN)}
    kolom, grup = [], []
    for s in subs:
        sub = objek[s.kode]
        asesmen = sorted(sub.asesmen.all(), key=lambda a: urut[a.jenis])
        if asesmen:
            grup.append({"sub": sub, "n": len(asesmen)})
        for a in asesmen:
            kolom.append({"asesmen": a, "sub": sub, "label": f"{sub.cpmk.kode}/{sub.kode} · {a.get_jenis_display()}"})
    return subs, objek, kolom, grup


def _versi(kolom):
    teks = "|".join(f"{k['asesmen'].pk}:{format(k['asesmen'].persen_dalam_sub.normalize(), 'f')}" for k in kolom)
    return hashlib.sha1(teks.encode()).hexdigest()[:12]


def _nilai_ctx(kelas):
    mk = kelas.mata_kuliah
    subs, objek, kolom, grup = _kolom_asesmen(mk)
    daftar = list(Pendaftaran.objects.filter(kelas=kelas).select_related("mahasiswa").order_by("mahasiswa__nim"))
    skor = hitung.skor_per_pendaftaran(p.pk for p in daftar)
    ambang = mk.kurikulum.prodi.ambang_sub_cpmk
    try:
        bobot.bobot_sub_terhadap_mk(subs, mk.sks)
        ada_bobot = True
    except ValueError:
        ada_bobot = False
    baris1, baris2 = [], []
    for p in daftar:
        sk = skor.get(p.pk, {})
        baris1.append({"p": p, "sel": [sk.get(k["asesmen"].pk) for k in kolom]})
        ns = hitung.nilai_sub_peserta(subs, objek, sk)
        baris2.append({"p": p, "mk": bobot.nilai_mk(subs, ns, mk.sks) if ada_bobot else None,
                       "sel": [{"nilai": ns[s.kode] if s.persen else None, "rendah": bool(s.persen) and ns[s.kode] < ambang}
                               for s in subs]})
    return {"kelas": kelas, "kolom": kolom, "grup": grup, "sub_kolom": [objek[s.kode] for s in subs],
            "baris1": baris1, "baris2": baris2, "ambang": ambang, "ada_bobot": ada_bobot}


def kelas_daftar(request, pk):
    mk = _mk(pk)
    if request.method == "POST":
        form = forms.KelasForm(request.POST, instance=Kelas(mata_kuliah=mk))
        if form.is_valid():
            kelas = form.save()
            messages.success(request, "Kelas dibuat.")
            return redirect("obe:kelas", pk=kelas.pk)
    else:
        form = forms.KelasForm(instance=Kelas(mata_kuliah=mk), initial={"nama_kelas": "A"})
    daftar = mk.kelas.annotate(jml=Count("pendaftaran")).order_by("-periode", "nama_kelas")
    return _rps(request, mk, "nilai", "obe/rps/kelas_daftar.html", {"form": form, "daftar": daftar})


def kelas_detail(request, pk):
    kelas = _kelas(pk)
    return _rps(request, kelas.mata_kuliah, "nilai", "obe/rps/kelas_detail.html", _nilai_ctx(kelas))


def kelas_template(request, pk):
    kelas = _kelas(pk)
    _, _, kolom, _ = _kolom_asesmen(kelas.mata_kuliah)
    if not kolom:
        messages.error(request, "Belum ada rencana asesmen. Isi tab Komponen Penilaian dulu.")
        return redirect("obe:kelas", pk=kelas.pk)
    daftar = list(Pendaftaran.objects.filter(kelas=kelas).select_related("mahasiswa").order_by("mahasiswa__nim"))
    skor = hitung.skor_per_pendaftaran(p.pk for p in daftar)
    peserta = [(p.mahasiswa.nim, p.mahasiswa.nama, [skor.get(p.pk, {}).get(k["asesmen"].pk) for k in kolom])
               for p in daftar]
    isi = excel_nilai.buat_template([k["label"] for k in kolom], [k["asesmen"].pk for k in kolom],
                                    kelas.pk, _versi(kolom), peserta)
    resp = HttpResponse(isi, content_type=EXCEL)
    resp["Content-Disposition"] = f'attachment; filename="nilai-{kelas.mata_kuliah.kode}-{kelas.periode}-{kelas.nama_kelas}.xlsx"'
    return resp


@require_POST
def kelas_unggah(request, pk):
    kelas = _kelas(pk)
    mk = kelas.mata_kuliah
    berkas = request.FILES.get("berkas")
    if not berkas:
        messages.error(request, "Pilih berkas Excel dulu.")
        return redirect("obe:kelas", pk=kelas.pk)
    _, _, kolom, _ = _kolom_asesmen(mk)
    versi = _versi(kolom)
    baris, galat, peringatan = excel_nilai.baca_template(
        berkas, kelas.pk, versi, [k["asesmen"].pk for k in kolom], [k["label"] for k in kolom])
    ada = set(Mahasiswa.objects.filter(nim__in=[r["nim"] for r in baris]).values_list("nim", flat=True))
    galat += [f"NIM {r['nim']}: nama wajib diisi untuk mahasiswa baru." for r in baris if r["nim"] not in ada and not r["nama"]]
    if galat:
        ctx = _nilai_ctx(kelas)
        ctx.update({"galat_unggah": galat[:50], "jml_galat": len(galat)})
        return _rps(request, mk, "nilai", "obe/rps/kelas_detail.html", ctx)
    peringatan += [f"NIM {r['nim']}: tahun angkatan tidak dapat dibaca dari karakter ke-5 dan ke-6 NIM."
                   for r in baris if tahun_angkatan(r["nim"]) is None]
    request.session["nilai_pratinjau"] = {
        "kelas": kelas.pk, "versi": versi, "peringatan": peringatan[:50],
        "baris": [{"nim": r["nim"], "nama": r["nama"],
                   "skor": {str(k): (str(v) if v is not None else None) for k, v in r["skor"].items()}} for r in baris]}
    return redirect("obe:kelas_pratinjau", pk=kelas.pk)


def _pratinjau(request, kelas):
    data = request.session.get("nilai_pratinjau")
    return data if data and data.get("kelas") == kelas.pk else None


def kelas_pratinjau(request, pk):
    kelas = _kelas(pk)
    data = _pratinjau(request, kelas)
    if not data:
        messages.warning(request, "Tidak ada unggahan yang menunggu disimpan.")
        return redirect("obe:kelas", pk=kelas.pk)
    ada = set(Mahasiswa.objects.filter(nim__in=[r["nim"] for r in data["baris"]]).values_list("nim", flat=True))
    terdaftar = set(Pendaftaran.objects.filter(kelas=kelas).values_list("mahasiswa_id", flat=True))
    baris = [{"nim": r["nim"], "nama": r["nama"], "angkatan": tahun_angkatan(r["nim"]), "kosong": sum(1 for v in r["skor"].values() if v is None),
              "status": "terdaftar" if r["nim"] in terdaftar else ("baru di kelas" if r["nim"] in ada else "mahasiswa baru")}
             for r in data["baris"]]
    return _rps(request, kelas.mata_kuliah, "nilai", "obe/rps/kelas_pratinjau.html", {
        "kelas": kelas, "baris": baris, "peringatan": data["peringatan"],
        "jml_baru": sum(1 for b in baris if b["status"] == "mahasiswa baru"),
        "jml_kosong": sum(b["kosong"] for b in baris)})


@require_POST
def kelas_simpan(request, pk):
    kelas = _kelas(pk)
    data = _pratinjau(request, kelas)
    if not data:
        messages.warning(request, "Tidak ada unggahan yang menunggu disimpan.")
        return redirect("obe:kelas", pk=kelas.pk)
    _, _, kolom, _ = _kolom_asesmen(kelas.mata_kuliah)
    if data["versi"] != _versi(kolom):
        request.session.pop("nilai_pratinjau", None)
        messages.error(request, "Rencana asesmen berubah setelah unggahan. Unduh template terbaru lalu unggah ulang.")
        return redirect("obe:kelas", pk=kelas.pk)
    prodi = kelas.mata_kuliah.kurikulum.prodi
    with transaction.atomic():
        for r in data["baris"]:
            m, _ = Mahasiswa.objects.get_or_create(nim=r["nim"], defaults={"nama": r["nama"], "prodi": prodi})
            p, _ = Pendaftaran.objects.get_or_create(mahasiswa=m, kelas=kelas)
            for aid, v in r["skor"].items():
                if v is None:  # sel kosong: nilai dihapus (dianggap 0 saat dihitung)
                    Nilai.objects.filter(pendaftaran=p, asesmen_id=int(aid)).delete()
                else:
                    Nilai.objects.update_or_create(pendaftaran=p, asesmen_id=int(aid), defaults={"skor": Decimal(v)})
    request.session.pop("nilai_pratinjau", None)
    messages.success(request, f"Nilai {len(data['baris'])} mahasiswa disimpan.")
    return redirect("obe:kelas", pk=kelas.pk)


@require_POST
def kelas_batal(request, pk):
    request.session.pop("nilai_pratinjau", None)
    return redirect("obe:kelas", pk=pk)


DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def rps_unduh(request, pk):
    """Unduh RPS (Word, landscape). Hanya bila semua pertemuan sudah dipetakan dan bermateri."""
    mk = _mk(pk)
    kendala = rps.masalah_unduh(mk)
    if kendala:
        for k in kendala:
            messages.error(request, "RPS belum dapat diunduh, " + k + ".")
        return redirect("obe:rps_pertemuan", pk=mk.pk)
    resp = HttpResponse(rps_docx.buat_rps(rps.data_rps(mk)), content_type=DOCX)
    resp["Content-Disposition"] = f'attachment; filename="RPS-{get_valid_filename(mk.kode)}.docx"'
    return resp


def eldiru_unduh(request, pk):
    """Unduh kerangka mata kuliah sebagai berkas cadangan Moodle (.mbz) untuk diimpor di Eldiru."""
    mk = _mk(pk)
    kendala = rps.masalah_unduh(mk)
    if kendala:
        for k in kendala:
            messages.error(request, "Ekspor belum dapat dilakukan, " + k + ".")
        return redirect("obe:rps_pertemuan", pk=mk.pk)
    resp = HttpResponse(mbz.buat_mbz(rps.data_mbz(mk)), content_type="application/gzip")
    resp["Content-Disposition"] = f'attachment; filename="RPS-{get_valid_filename(mk.kode)}.mbz"'
    return resp


# ======================================================================= Hasil
STATUS = {"tercapai": ("Tercapai*", "badge-success"), "berjalan": ("Berjalan", "badge-info"),
          "di_bawah_ambang": ("Belum tercapai*", "badge-warning"), "belum_ditempuh": ("Belum ada nilai", "badge-ghost")}


def _tampil(st):
    """Statistik kelas -> dict siap tampil (atau None bila belum ada data)."""
    if not st or st["rata"] is None:
        return None
    lulus, peserta, persen = st["tercapai"]
    return {"rata": st["rata"], "min": st["min"], "median": st["median"], "maks": st["maks"],
            "lulus": lulus, "peserta": peserta, "persen": persen, "persen_int": int(round(persen))}


def rps_hasil(request, pk):
    """Tab Hasil pada RPS: capaian satu kelas mata kuliah terhadap CPL dan Sub-CPMK."""
    mk = _mk(pk)
    daftar = list(mk.kelas.annotate(n=Count("pendaftaran")).order_by("-periode", "nama_kelas"))
    kelas = next((k for k in daftar if str(k.pk) == request.GET.get("kelas")), daftar[0] if daftar else None)
    ctx = {"daftar": daftar, "kelas": kelas, "ambang": mk.kurikulum.prodi.ambang_cpl}
    if kelas:
        try:
            hasil = hitung.capaian_kelas(kelas)
        except ValueError:
            ctx["perlu_pertemuan"] = True
        else:
            grup = []
            for r in mk.rencana_cpl.select_related("cpl").order_by("cpl__kode"):
                kode = r.cpl.kode
                subs = [(label, _tampil(hasil["sub_cpmk"].get(label)))
                        for label, c in sorted(hasil["sub_cpl"].items()) if c == kode]
                grup.append({"cpl": kode, "st": _tampil(hasil["cpl"].get(kode)), "subs": subs})
            ctx.update({"hasil": hasil, "grup": grup})
    return _rps(request, mk, "hasil", "obe/rps/hasil.html", ctx)


def rps_soal(request, pk):
    mk = _mk(pk)
    jenis = request.GET.get("jenis", "uts").lower()
    if jenis not in ("uts", "uas"):
        return HttpResponse("Jenis ujian tidak valid.", status=400)
    try:
        jumlah = int(request.GET.get("jumlah", "4"))
    except (ValueError, TypeError):
        return HttpResponse("Jumlah soal harus berupa bilangan bulat.", status=400)
    if not 1 <= jumlah <= 50:
        return HttpResponse("Jumlah soal harus antara 1 dan 50.", status=400)
    periode = request.GET.get("periode", "").strip()
    if len(periode) > 30:
        return HttpResponse("Periode terlalu panjang.", status=400)
    try:
        rows, total = soal_ujian.data_soal(mk, jenis)
    except ValueError:
        rows, total = [], None
    if request.GET.get("unduh") == "1":
        if total is None:
            return HttpResponse("Petakan pertemuan ke Sub-CPMK terlebih dahulu.", status=400)
        isi = soal_ujian.buat_docx(mk, jenis, periode, jumlah, rows)
        response = HttpResponse(isi, content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document")
        response["Content-Disposition"] = f'attachment; filename="soal-{jenis}-{get_valid_filename(mk.kode)}.docx"'
        return response
    return _rps(request, mk, "soal", "obe/rps/soal.html", {
        "jenis": jenis, "jumlah": jumlah, "nomor_soal": range(1, jumlah + 1),
        "periode": periode, "periode_daftar": mk.kelas.order_by("-periode").values_list("periode", flat=True).distinct(),
        "rows": rows, "total": total,
    })

def portofolio_unduh(request, pk):
    mk = _mk(pk)
    kelas = get_object_or_404(Kelas, pk=request.GET.get("kelas"), mata_kuliah=mk)
    try:
        isi = portofolio.buat(kelas)
    except ValueError:
        messages.error(request, "Isi tab Pertemuan terlebih dahulu agar portofolio dapat dihitung.")
        return redirect("obe:rps_hasil", pk=mk.pk)
    response = HttpResponse(isi, content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document")
    response["Content-Disposition"] = f'attachment; filename="portofolio-{get_valid_filename(mk.kode)}-{kelas.pk}.docx"'
    return response

def _capaian(request, k, aktif, template, ctx):
    ctx.update({"kurikulum": k, "aktif": aktif, "ambang": k.prodi.ambang_cpl,
                "tabs": [("mahasiswa", "Per mahasiswa", reverse("obe:capaian", args=[k.pk])),
                         ("kelas", "Per kelas mata kuliah", reverse("obe:capaian_kelas", args=[k.pk])),
                         ("angkatan", "Per angkatan", reverse("obe:capaian_angkatan", args=[k.pk]))]})
    return render(request, template, ctx)


def _mahasiswa_kurikulum(k):
    return Mahasiswa.objects.filter(pendaftaran__kelas__mata_kuliah__kurikulum=k).distinct().order_by("nim")


def capaian_per_mahasiswa(request, pk):
    k = get_object_or_404(Kurikulum.objects.select_related("prodi"), pk=pk)
    semua = list(_mahasiswa_kurikulum(k))
    m = next((x for x in semua if x.nim == request.GET.get("nim")), semua[0] if semua else None)
    ctx = {"semua": semua, "m": m}
    if m:
        periode = sorted({p.kelas.periode for p in Pendaftaran.objects.filter(
            mahasiswa=m, kelas__mata_kuliah__kurikulum=k).select_related("kelas")})
        per_periode = [hitung.capaian_mahasiswa(m, k, p) for p in periode]
        akhir = per_periode[-1]
        seri = {}
        for i, baris in enumerate(akhir):
            nilai = [(pp[i]["nilai_sementara"]) for pp in per_periode]
            if any(v is not None for v in nilai):
                seri[baris["cpl"]] = nilai
        baris = [{**r, "status_label": STATUS[r["status"]][0], "status_kelas": STATUS[r["status"]][1],
                  "cakupan_int": int(r["cakupan"])} for r in akhir]
        ctx.update({"baris": baris, "periode": periode,
                    "grafik": mark_safe(grafik.grafik_garis(periode, seri, k.prodi.ambang_cpl)) if seri else ""})
    return _capaian(request, k, "mahasiswa", "obe/capaian/mahasiswa.html", ctx)


def capaian_diagnosis(request, pk):
    k = get_object_or_404(Kurikulum.objects.select_related("prodi"), pk=pk)
    m = get_object_or_404(_mahasiswa_kurikulum(k), nim=request.GET.get("nim", ""))
    kode = request.GET.get("cpl", "")
    baris = next((r for r in hitung.capaian_mahasiswa(m, k) if r["cpl"] == kode), None)
    if baris is None:
        raise Http404("CPL tidak ditemukan")
    baris["status_label"], baris["status_kelas"] = STATUS[baris["status"]]
    return _capaian(request, k, "mahasiswa", "obe/capaian/diagnosis.html", {"m": m, "baris": baris})

def capaian_per_kelas(request, pk):
    k = get_object_or_404(Kurikulum.objects.select_related("prodi"), pk=pk)
    daftar = (Kelas.objects.filter(mata_kuliah__kurikulum=k).select_related("mata_kuliah")
              .annotate(n=Count("pendaftaran")).order_by("-periode", "mata_kuliah__kode", "nama_kelas"))
    return _capaian(request, k, "kelas", "obe/capaian/kelas.html", {"daftar": daftar})


def capaian_per_angkatan(request, pk):
    k = get_object_or_404(Kurikulum.objects.select_related("prodi"), pk=pk)
    semua = list(_mahasiswa_kurikulum(k))
    tahun_ada = sorted({m.tahun_angkatan for m in semua if m.tahun_angkatan})
    try:
        tahun = int(request.GET.get("angkatan", ""))
    except ValueError:
        tahun = tahun_ada[-1] if tahun_ada else None
    ctx = {"tahun_ada": tahun_ada, "tahun": tahun, "tanpa_angkatan": sum(1 for m in semua if not m.tahun_angkatan)}
    if tahun in tahun_ada:
        peserta = [m for m in semua if m.tahun_angkatan == tahun]
        baris = hitung.capaian_kelompok(peserta, k)
        label = grafik.label_sebaran(baris[0]["batas"]) if baris else []
        kelas_warna = ["bg-red-300 text-red-900", "bg-amber-200 text-amber-900", "bg-teal-200 text-teal-900", "bg-teal-700 text-white"]
        for b in baris:
            total = sum(b["sebaran"]) or 1
            b["segmen"] = [{"n": n, "persen": 100 * n / total, "label": label[i], "kelas": kelas_warna[i % 4]}
                           for i, n in enumerate(b["sebaran"])]
            b["tercapai_persen"] = int(round(b["tercapai"][2])) if b["tercapai"] else None
            b["cakupan_int"] = int(b["rata_cakupan"]) if b["rata_cakupan"] is not None else 0
        ctx.update({"baris": baris, "jumlah": len(peserta), "legenda": list(zip(label, kelas_warna))})
    return _capaian(request, k, "angkatan", "obe/capaian/angkatan.html", ctx)
