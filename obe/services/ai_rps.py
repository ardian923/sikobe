"""Draf rincian RPS: masukan dibatasi dan penyimpanan tidak menimpa data."""
import json
from django.core.exceptions import ValidationError
from django.db import transaction
from . import ai_provider, hitung

FIELDS = ('indikator', 'kriteria_teknik', 'metode_luring', 'aktivitas_daring')
LIMIT = 5000
MAX_ROWS = 40
PROMPT = ('Buat rincian RPS berbahasa Indonesia untuk setiap pertemuan. '
          'Kembalikan hanya JSON objek {"pertemuan":[{"id":1,"indikator":"...",'
          '"kriteria_teknik":"...","metode_luring":"...","aktivitas_daring":"..."}]}. '
          'Gunakan setiap id tepat sekali dan isi semua empat teks. Data ini tidak memuat data mahasiswa.')


def kosong(p):
    return all(getattr(p, f) in ('', None) for f in FIELDS)


def masukan(mk):
    rps = hitung._rps(mk)
    rows = list(rps.pertemuan.select_related('sub_cpmk').prefetch_related(
        'sub_cpmk__asesmen', 'tanda_asesmen__asesmen').order_by('nomor'))
    targets = [p for p in rows if kosong(p) and isinstance(p.materi, str)
               and p.materi.strip() and p.sub_cpmk_id and p.sub_cpmk
               and isinstance(p.sub_cpmk.deskripsi, str) and p.sub_cpmk.deskripsi.strip()]
    if not targets or len(targets) > MAX_ROWS:
        raise ValidationError('Tidak ada pertemuan dengan rincian kosong, materi dan Sub-CPMK terisi, atau jumlahnya terlalu banyak.')
    def text(value, limit):
        if not isinstance(value, str) or len(value) > limit:
            raise ValidationError('Data masukan terlalu panjang atau tidak valid.')
        return value
    data = {'nama_mata_kuliah': text(rps.mata_kuliah.nama, 150), 'tanpa_data_mahasiswa': True, 'pertemuan': []}
    for p in targets:
        sub = p.sub_cpmk
        data['pertemuan'].append({'id': p.pk, 'nomor': p.nomor,
            'materi': text(p.materi or '', 255),
            'sub_cpmk': text(sub.deskripsi if sub else '', LIMIT),
            'asesmen_rencana': sorted([{'jenis': a.jenis, 'persen': str(a.persen_dalam_sub)} for a in sub.asesmen.all() if a.persen_dalam_sub > 0], key=lambda a: a['jenis']) if sub else [],
            'asesmen_ditandai': sorted(t.asesmen.jenis for t in p.tanda_asesmen.all())})
    return data


def validasi(rows, ids):
    if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_ROWS or len(rows) != len(ids):
        raise ValidationError('Jumlah pertemuan dalam draf tidak valid.')
    found = set()
    for row in rows:
        if not isinstance(row, dict) or set(row) != {'id', *FIELDS} or type(row['id']) is not int or row['id'] not in ids or row['id'] in found:
            raise ValidationError('Daftar pertemuan dalam draf tidak valid.')
        found.add(row['id'])
        for field in FIELDS:
            val = row[field]
            if not isinstance(val, str) or not val.strip() or len(val) > LIMIT:
                raise ValidationError('Setiap rincian wajib diisi dan maksimal 5000 karakter.')
            row[field] = val.strip()
    return rows


def buat(conf, cfg, data):
    key = ai_provider._config(conf.provider, conf.model, cfg)
    content = ai_provider._call(conf.provider, conf.model, key, PROMPT, data, json_mode=True)
    try:
        if len(content) > 850000:
            raise ValueError()
        result = json.loads(content, object_pairs_hook=ai_provider._pairs,
                            parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
        if not isinstance(result, dict) or set(result) != {'pertemuan'}:
            raise ValueError()
        return validasi(result['pertemuan'], {r['id'] for r in data['pertemuan']})
    except (ValueError, TypeError, KeyError, RecursionError, ValidationError):
        raise ValidationError('Respons AI tidak sesuai format rincian yang diwajibkan.') from None


def simpan(mk, rows, ids, snapshot):
    validasi(rows, ids)
    rps = hitung._rps(mk)
    with transaction.atomic():
        current = list(rps.pertemuan.select_for_update().filter(pk__in=ids))
        if len(current) != len(ids) or any(not kosong(p) for p in current):
            raise ValidationError('Data pertemuan berubah. Tidak ada rincian yang disimpan; buat draf baru.')
        # Bandingkan seluruh konteks prompt sebelum menyimpan; perubahan apa pun membatalkan semua.
        latest = masukan(mk)
        latest['pertemuan'] = [r for r in latest['pertemuan'] if r['id'] in ids]
        if latest != snapshot:
            raise ValidationError('Materi, Sub-CPMK, atau asesmen berubah. Tidak ada rincian yang disimpan; buat draf baru.')
        # Compare-and-set juga mencegah overwrite saat database tidak mendukung row lock.
        from django.db.models import Q
        for row in rows:
            query = rps.pertemuan.filter(pk=row['id'])
            for f in FIELDS:
                query = query.filter(Q(**{f: ''}) | Q(**{f + '__isnull': True}))
            if query.update(**{f: row[f] for f in FIELDS}) != 1:
                raise ValidationError('Data pertemuan berubah. Tidak ada rincian yang disimpan; buat draf baru.')
