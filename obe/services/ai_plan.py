"""Validasi dan simpan rencana AI; tidak memanggil penyedia AI.

Referensi sub memakai label model: ``<kode CPMK>/<kode SubCPMK>``.
Semua penulis rencana yang berjalan bersamaan harus mengunci MataKuliah yang sama
sebelum memodifikasi turunannya; select_for_update tidak efektif pada SQLite.
"""
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.db import transaction

from obe.models import (MataKuliah, RencanaCPLMK, CPMK, SubCPMK, Asesmen,
                        Pertemuan, PertemuanAsesmen, Nilai, JenisAsesmen)


def _gagal(pesan):
    raise ValidationError(pesan)


def _teks(value, nama, maksimum=None):
    if not isinstance(value, str) or not value.strip():
        _gagal(f"{nama} wajib berupa teks yang tidak kosong.")
    value = value.strip()
    if maksimum and len(value) > maksimum:
        _gagal(f"{nama} terlalu panjang (maksimum {maksimum}).")
    return value


def _obj(value, nama):
    if not isinstance(value, dict):
        _gagal(f"{nama} harus berupa objek.")
    return value


def _list(value, nama):
    if not isinstance(value, list):
        _gagal(f"{nama} harus berupa daftar.")
    return value


def validasi_rencana(mata_kuliah, data):
    """Validasi payload terhadap CPL terencana; kembalikan bentuk ternormalisasi.

    ``cpl`` adalah kode CPL, bukan primary key. ``sub`` pada pertemuan adalah
    label gabungan ``KODECPMK/KODESUB``. Melempar ValidationError.
    Hasil ini bukan otorisasi menyimpan: simpan_rencana memvalidasi ulang.
    """
    data = _obj(data, "Rencana")
    cpls = {c.kode: c for c in (x.cpl for x in RencanaCPLMK.objects.filter(
        mata_kuliah=mata_kuliah).select_related("cpl")) if c.kurikulum_id == mata_kuliah.kurikulum_id}
    if not cpls:
        _gagal("Setidaknya satu CPL rencana wajib tersedia.")
    if len(cpls) > 16:
        _gagal("Rencana memiliki lebih dari 16 CPL; setiap CPL membutuhkan Sub-CPMK dan pertemuan, tetapi hanya tersedia 16 pertemuan.")
    daftar = _list(data.get("cpmk"), "cpmk")
    jumlah = max(4, len(cpls))
    if len(daftar) != jumlah:
        _gagal(f"Harus ada tepat {jumlah} CPMK untuk {len(cpls)} CPL rencana.")
    if not daftar:
        _gagal("Setidaknya satu CPMK wajib diisi.")
    hasil, subs, kode_cpmk, cpl_terwakili = [], {}, set(), set()
    if len(daftar) > 50:
        _gagal("Maksimal 50 CPMK.")
    for item in daftar:
        item = _obj(item, "CPMK")
        kode = _teks(item.get("kode"), "Kode CPMK", 20)
        if "/" in kode:
            _gagal("Kode CPMK tidak boleh mengandung garis miring.")
        if kode in kode_cpmk:
            _gagal(f"Kode CPMK duplikat: {kode}.")
        kode_cpmk.add(kode)
        deskripsi = _teks(item.get("deskripsi"), "Deskripsi CPMK")
        cpl = _teks(item.get("cpl"), "CPL")
        if cpl not in cpls:
            _gagal(f"CPL {cpl} tidak direncanakan untuk mata kuliah ini.")
        cpl_terwakili.add(cpl)
        daftar_sub = _list(item.get("sub"), "sub")
        if len(daftar_sub) != 1:
            _gagal(f"CPMK {kode} harus memiliki tepat satu Sub-CPMK.")
        if len(daftar_sub) > 100:
            _gagal("Terlalu banyak Sub-CPMK.")
        normalized_sub, kode_sub = [], set()
        for sub in daftar_sub:
            sub = _obj(sub, "Sub-CPMK")
            skode = _teks(sub.get("kode"), "Kode Sub-CPMK", 20)
            if "/" in skode:
                _gagal("Kode Sub-CPMK tidak boleh mengandung garis miring.")
            if skode in kode_sub:
                _gagal(f"Kode Sub-CPMK duplikat pada {kode}: {skode}.")
            kode_sub.add(skode)
            label = f"{kode}/{skode}"
            if label in subs:
                _gagal(f"Label Sub-CPMK tidak unik: {label}.")
            sdesc = _teks(sub.get("deskripsi"), "Deskripsi Sub-CPMK")
            asesmen = _obj(sub.get("asesmen"), "asesmen")
            if not asesmen:
                _gagal(f"Asesmen {label} wajib diisi.")
            persen = {}
            for jenis, nilai in asesmen.items():
                if jenis not in JenisAsesmen.values:
                    _gagal(f"Jenis asesmen tidak dikenal: {jenis}.")
                if isinstance(nilai, bool) or not isinstance(nilai, (int, float, str, Decimal)):
                    _gagal(f"Persentase {jenis} tidak valid.")
                try:
                    n = Decimal(str(nilai))
                    if not n.is_finite() or n < 0 or n > 100 or n.as_tuple().exponent < -2:
                        _gagal(f"Persentase {jenis} harus 0–100 dengan maksimal dua desimal.")
                except (InvalidOperation, ValueError):
                    _gagal(f"Persentase {jenis} tidak valid.")
                persen[jenis] = n
            if sum(persen.values(), Decimal(0)) != 100:
                _gagal(f"Total asesmen {label} harus 100.")
            s = {"kode": skode, "deskripsi": sdesc, "label": label, "asesmen": persen}
            subs[label] = s
            normalized_sub.append(s)
        hasil.append({"kode": kode, "deskripsi": deskripsi, "cpl": cpls[cpl], "sub": normalized_sub})
    if cpl_terwakili != set(cpls):
        _gagal("Semua CPL rencana harus terwakili oleh CPMK.")
    meetings = _list(data.get("pertemuan"), "pertemuan")
    if len(meetings) != 16:
        _gagal("Harus ada tepat 16 pertemuan.")
    numbers, normalized_meetings = set(), []
    for meeting in meetings:
        meeting = _obj(meeting, "Pertemuan")
        nomor = meeting.get("nomor")
        if type(nomor) is not int or not 1 <= nomor <= 16 or nomor in numbers:
            _gagal("Nomor pertemuan harus unik dari 1 sampai 16.")
        numbers.add(nomor)
        label = _teks(meeting.get("sub"), "Sub-CPMK pertemuan")
        if label not in subs:
            _gagal(f"Sub-CPMK pertemuan tidak dikenal: {label}.")
        materi = _teks(meeting.get("materi"), "Materi", 255)
        tanda = _list(meeting.get("asesmen"), "Asesmen pertemuan")
        seen = set()
        for jenis in tanda:
            if not isinstance(jenis, str) or jenis not in subs[label]["asesmen"] or jenis in seen:
                _gagal(f"Tanda asesmen pertemuan {nomor} tidak valid atau duplikat.")
            seen.add(jenis)
        normalized_meetings.append({"nomor": nomor, "sub": label, "materi": materi, "asesmen": tanda})
    if {p["sub"] for p in normalized_meetings} != set(subs):
        _gagal("Setiap Sub-CPMK harus dipetakan pada setidaknya satu pertemuan.")
    return {"cpmk": hasil, "pertemuan": normalized_meetings}


def _pastikan_kosong(rps):
    # Bahkan CPMK yang belum lengkap adalah data pengguna dan tidak boleh ditimpa.
    if CPMK.objects.filter(rps=rps).exists() or Nilai.objects.filter(
            pendaftaran__kelas__rps=rps).exists():
        _gagal("Mata kuliah sudah memiliki rencana atau nilai; tidak dapat mengganti data.")
    for meeting in Pertemuan.objects.filter(rps=rps).prefetch_related("tanda_asesmen"):
        if meeting.sub_cpmk_id is not None or meeting.materi.strip() or meeting.tanda_asesmen.exists():
            _gagal("Pertemuan sudah berisi data; tidak dapat mengganti data.")


def simpan_rencana(mata_kuliah, data):
    """Validasi ulang dan simpan atomik tanpa mengganti rencana yang sudah ada.

    Mengembalikan MataKuliah yang dikunci. Pertemuan default kosong dipakai ulang;
    nomor default di luar 1–16 ditolak, bukan dihapus.
    """
    with transaction.atomic():
        from .hitung import _rps
        rps = _rps(mata_kuliah)
        rps = type(rps).objects.select_for_update().get(pk=rps.pk)
        mk = rps.mata_kuliah
        _pastikan_kosong(rps)
        rencana = validasi_rencana(mk, data)
        existing = {p.nomor: p for p in Pertemuan.objects.filter(rps=rps)}
        if any(n not in range(1, 17) for n in existing):
            _gagal("Pertemuan kosong bernomor di luar 1–16 tidak dapat diganti.")
        mapping = {}
        for c in rencana["cpmk"]:
            cpmk = CPMK.objects.create(rps=rps, kode=c["kode"], deskripsi=c["deskripsi"], cpl=c["cpl"])
            for s in c["sub"]:
                sub = SubCPMK.objects.create(cpmk=cpmk, cpl=c["cpl"], kode=s["kode"], deskripsi=s["deskripsi"])
                asesmen = {jenis: Asesmen.objects.create(sub_cpmk=sub, jenis=jenis, persen_dalam_sub=nilai)
                           for jenis, nilai in s["asesmen"].items()}
                mapping[s["label"]] = (sub, asesmen)
        for p in rencana["pertemuan"]:
            sub, asesmen = mapping[p["sub"]]
            meeting = existing.get(p["nomor"])
            if meeting is None:
                meeting = Pertemuan.objects.create(rps=rps, nomor=p["nomor"], sub_cpmk=sub, materi=p["materi"])
            else:
                meeting.sub_cpmk, meeting.materi = sub, p["materi"]
                meeting.save(update_fields=["sub_cpmk", "materi"])
            for jenis in p["asesmen"]:
                PertemuanAsesmen.objects.create(pertemuan=meeting, asesmen=asesmen[jenis])
        return rps
