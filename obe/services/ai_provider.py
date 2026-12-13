"""Layanan AI tanpa dependensi tambahan; tidak membaca data mahasiswa atau nilai.

Konfigurasi Django: AI_PROVIDERS = {provider: {'api_key': ..., 'models': [...]}}
Model yang dikirim wajib termasuk daftar tersebut. Masukan hanya metadata mata kuliah
(kode, nama, sks, deskripsi) dan CPL (kode, deskripsi), bukan objek model mentah.
"""
import json
import math
import re
from urllib.request import Request, urlopen

PROVIDERS = frozenset({'openai', 'gemini', 'anthropic', 'classai'})
JENIS_ASESMEN = frozenset({'aktivitas', 'proyek', 'tugas', 'quiz', 'uts', 'uas'})
TIMEOUT = 30
MAX_RESPONSE_BYTES = 1_000_000

PROMPT_DESKRIPSI = (
    'Anda ahli kurikulum OBE. Tulis deskripsi singkat mata kuliah dalam bahasa Indonesia '
    'berdasarkan metadata yang diberikan. Kembalikan hanya teks deskripsi, tanpa markdown.'
)
PROMPT_RENCANA = (
    'Anda ahli kurikulum OBE. Buat rencana mata kuliah berdasarkan metadata dan CPL yang '
    'diberikan. Kembalikan hanya JSON valid tanpa markdown dengan bentuk persis '
    '{"cpmk":[{"kode":"...","deskripsi":"...","cpl":"KODECPL",'
    '"sub":[{"kode":"...","deskripsi":"...","asesmen":{"jenis":100}}]}],'
    '"pertemuan":[{"nomor":1,"sub":"KODECPMK/KODESUB","materi":"...",'
    '"asesmen":["jenis"]}]}. Jenis asesmen hanya aktivitas, proyek, tugas, quiz, uts, uas. '
    'Jumlah persen asesmen setiap sub adalah 100. CPL harus berasal dari daftar masukan. '
    'Jika jumlah CPL 1 sampai 4, buat tepat 4 CPMK; jika lebih dari 4 CPL, '
    'buat tepat satu CPMK untuk setiap CPL. Semua CPL masukan wajib terwakili. '
    'Setiap CPMK wajib memiliki tepat satu Sub-CPMK. '
    'Buat tepat 16 pertemuan bernomor 1 sampai 16, masing-masing satu kali. '
    'Setiap sub dirujuk oleh sedikitnya satu pertemuan; asesmen pertemuan harus '
    'terdaftar pada sub yang dirujuk. Kode unik dan tidak mengandung garis miring.'
)


class AIProviderError(Exception):
    """Pesan aman untuk ditampilkan; tidak pernah memuat respons upstream atau kredensial."""


def _text(value, limit, *, allow_empty=False):
    if not isinstance(value, str) or len(value) > limit or (not allow_empty and not value.strip()):
        raise AIProviderError('Data masukan atau respons AI tidak valid.')
    return value.strip()


def _code(value):
    value = _text(value, 20)
    if not re.fullmatch(r'[A-Za-z0-9_.-]+', value):
        raise AIProviderError('Data masukan atau respons AI tidak valid.')
    return value


def _input(mata_kuliah, cpl, *, description_only=False):
    # Explicit allowlist: arbitrary extra keys (including NIM/nilai) are never serialized.
    if not isinstance(mata_kuliah, dict) or not isinstance(cpl, list) or len(cpl) > 100:
        raise AIProviderError('Data masukan AI tidak valid.')
    sks = mata_kuliah.get('sks')
    if not description_only and (type(sks) is not int or not 1 <= sks <= 20):
        raise AIProviderError('Data masukan AI tidak valid.')
    mk = {'nama': _text(mata_kuliah.get('nama'), 150)}
    if not description_only:
        mk.update({'sks': sks, 'deskripsi': _text(mata_kuliah.get('deskripsi', ''), 5000, allow_empty=True)})
    if any(not isinstance(item, dict) for item in cpl):
        raise AIProviderError('Data masukan AI tidak valid.')
    items = [{'kode': _code(item.get('kode')), 'deskripsi': _text(item.get('deskripsi'), 5000)} for item in cpl]
    if len({x['kode'] for x in items}) != len(items):
        raise AIProviderError('Data masukan AI tidak valid.')
    return {'mata_kuliah': mk, 'cpl': items}


def _config(provider, model, config):
    if provider not in PROVIDERS or not isinstance(model, str):
        raise AIProviderError('Konfigurasi provider AI tidak valid.')
    if config is None:
        try:
            from django.conf import settings
            config = getattr(settings, 'AI_PROVIDERS', {})
        except Exception:
            raise AIProviderError('Konfigurasi provider AI tidak tersedia.') from None
    if not isinstance(config, dict) or not isinstance(config.get(provider), dict):
        raise AIProviderError('Konfigurasi provider AI tidak valid.')
    conf = config[provider]
    key, models = conf.get('api_key'), conf.get('models')
    if (not isinstance(key, str) or not key.strip() or '\n' in key or '\r' in key
            or not isinstance(models, (list, tuple)) or not models
            or any(not isinstance(x, str) or not re.fullmatch(r'[A-Za-z0-9_.-]+', x) for x in models)
            or model not in models):
        raise AIProviderError('Konfigurasi provider AI tidak valid.')
    return key


def _call(provider, model, key, prompt, data, json_mode=False):
    user = json.dumps(data, ensure_ascii=False, allow_nan=False)
    headers = {'Content-Type': 'application/json'}
    if provider in ('openai', 'classai'):
        url = ('https://api.openai.com/v1/chat/completions' if provider == 'openai'
               else 'https://router.classai.id/v1/chat/completions')
        headers['Authorization'] = 'Bearer ' + key
        body = {'model': model, 'messages': [{'role': 'system', 'content': prompt}, {'role': 'user', 'content': user}]}
        if json_mode:
            body['response_format'] = {'type': 'json_object'}
    elif provider == 'gemini':
        url = 'https://generativelanguage.googleapis.com/v1beta/models/' + model + ':generateContent'
        headers['x-goog-api-key'] = key
        body = {'systemInstruction': {'parts': [{'text': prompt}]}, 'contents': [{'role': 'user', 'parts': [{'text': user}]}]}
        if json_mode:
            body['generationConfig'] = {'responseMimeType': 'application/json'}
    else:
        url = 'https://api.anthropic.com/v1/messages'
        headers.update({'x-api-key': key, 'anthropic-version': '2023-06-01'})
        body = {'model': model, 'max_tokens': 8192, 'system': prompt, 'messages': [{'role': 'user', 'content': user}]}
    try:
        request = Request(url, data=json.dumps(body, ensure_ascii=False).encode('utf-8'), headers=headers, method='POST')
        with urlopen(request, timeout=TIMEOUT) as response:
            raw = response.read(MAX_RESPONSE_BYTES + 1)
        if len(raw) > MAX_RESPONSE_BYTES:
            raise ValueError()
        result = json.loads(raw.decode('utf-8'))
        if provider in ('openai', 'classai'):
            if result['choices'][0].get('finish_reason') != 'stop':
                raise ValueError()
            content = result['choices'][0]['message']['content']
        elif provider == 'gemini':
            candidate = result['candidates'][0]
            if candidate.get('finishReason') != 'STOP':
                raise ValueError()
            content = ''.join(part['text'] for part in candidate['content']['parts'])
        else:
            if result.get('stop_reason') != 'end_turn':
                raise ValueError()
            content = ''.join(part['text'] for part in result['content'] if part.get('type') == 'text')
        return _text(content, MAX_RESPONSE_BYTES)
    except Exception:
        # Suppress exception chaining, upstream response body and secrets from callers/logs.
        raise AIProviderError('Layanan AI gagal atau memberikan respons tidak valid.') from None


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate key')
        result[key] = value
    return result


def _validate_plan(plan, allowed_cpl):
    def keys(obj, expected):
        if not isinstance(obj, dict) or set(obj) != set(expected):
            raise ValueError()
    def array(obj, maximum, minimum=1):
        if not isinstance(obj, list) or not minimum <= len(obj) <= maximum:
            raise ValueError()
    keys(plan, ('cpmk', 'pertemuan'))
    array(plan['cpmk'], 100)
    if not allowed_cpl or len(plan['cpmk']) != max(4, len(allowed_cpl)):
        raise ValueError()
    array(plan['pertemuan'], 16, 16)
    codes, subs, represented = set(), {}, set()
    for c in plan['cpmk']:
        keys(c, ('kode', 'deskripsi', 'cpl', 'sub'))
        code = _code(c['kode']); _text(c['deskripsi'], 5000)
        if code in codes or c['cpl'] not in allowed_cpl:
            raise ValueError()
        codes.add(code); represented.add(c['cpl']); array(c['sub'], 1, 1)
        for s in c['sub']:
            keys(s, ('kode', 'deskripsi', 'asesmen'))
            subcode = _code(s['kode']); _text(s['deskripsi'], 5000)
            ref = code + '/' + subcode
            a = s['asesmen']
            if ref in subs or not isinstance(a, dict) or not a or not set(a) <= JENIS_ASESMEN:
                raise ValueError()
            if any(type(v) not in (int, float) or not math.isfinite(v) or not 0 <= v <= 100 for v in a.values()):
                raise ValueError()
            if not math.isclose(sum(a.values()), 100, abs_tol=0.000001):
                raise ValueError()
            subs[ref] = set(a)
    if represented != allowed_cpl:
        raise ValueError()
    numbers, used = set(), set()
    for meeting in plan['pertemuan']:
        keys(meeting, ('nomor', 'sub', 'materi', 'asesmen'))
        n, ref, a = meeting['nomor'], meeting['sub'], meeting['asesmen']
        if type(n) is not int or not 1 <= n <= 100 or n in numbers or not isinstance(ref, str) or ref not in subs:
            raise ValueError()
        _text(meeting['materi'], 255, allow_empty=True)
        array(a, 6, 0)
        if any(not isinstance(x, str) or x not in subs[ref] for x in a) or len(set(a)) != len(a):
            raise ValueError()
        numbers.add(n); used.add(ref)
    if numbers != set(range(1, 17)) or used != set(subs):
        raise ValueError()
    return plan


def buat_deskripsi(provider, model, mata_kuliah, cpl, *, config=None):
    """Hasilkan teks deskripsi; config opsional menggantikan settings.AI_PROVIDERS."""
    data = _input(mata_kuliah, cpl, description_only=True)
    payload = {'mata_kuliah': {'nama': data['mata_kuliah']['nama']}, 'cpl': data['cpl']}
    return _call(provider, model, _config(provider, model, config), PROMPT_DESKRIPSI, payload)


def buat_rencana(provider, model, mata_kuliah, cpl, *, config=None):
    """Hasilkan dict rencana tervalidasi; tidak menyimpan perubahan ke database."""
    data = _input(mata_kuliah, cpl)
    if not data['cpl']:
        raise AIProviderError('Daftar CPL wajib diisi untuk membuat rencana.')
    if len(data['cpl']) > 16:
        raise AIProviderError('Rencana memiliki lebih dari 16 CPL; setiap CPL membutuhkan Sub-CPMK dan pertemuan, tetapi hanya tersedia 16 pertemuan.')
    payload = {'mata_kuliah': {k: data['mata_kuliah'][k] for k in ('nama', 'sks', 'deskripsi')}, 'cpl': data['cpl']}
    content = _call(provider, model, _config(provider, model, config), PROMPT_RENCANA, payload, json_mode=True)
    try:
        plan = json.loads(content, object_pairs_hook=_pairs, parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
        return _validate_plan(plan, {item['kode'] for item in data['cpl']})
    except (ValueError, TypeError, KeyError, AIProviderError, RecursionError):
        raise AIProviderError('Respons rencana AI tidak sesuai format yang diwajibkan.') from None
