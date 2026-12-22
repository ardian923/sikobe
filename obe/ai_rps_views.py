"""Alur persetujuan, pratinjau, dan simpan eksplisit rincian pertemuan."""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_POST, require_http_methods
from .ai_views import _context
from .views import _mk, _pilihan_wajib
from .services import ai_provider, ai_rps

SESSION_KEY = 'ai_rps_draft'

@never_cache
@login_required
@require_POST
def generate(request, pk):
    mk = _mk(pk)
    rps = _pilihan_wajib(request, mk)
    if request.POST.get('setuju') != '1':
        return HttpResponse('Persetujuan pengiriman data diperlukan.', status=400)
    try:
        data = ai_rps.masukan(rps)
        conf, cfg = _context(request.user)
        rows = ai_rps.buat(conf, cfg, data)
        request.session[SESSION_KEY] = {'user': request.user.pk, 'rps': rps.pk, 'rows': rows,
                                        'nomor': {str(r['id']): r['nomor'] for r in data['pertemuan']}, 'snapshot': data}
        return redirect('obe:ai_rps_preview', pk=pk)
    except ValidationError as e:
        messages.error(request, '; '.join(e.messages))
    except Exception:
        # Jangan tampilkan rincian exception/upstream atau kredensial.
        messages.error(request, 'Bantuan AI tidak dapat diproses. Periksa pengaturan dan coba lagi.')
    return redirect('obe:rps_pertemuan', pk=pk)

@sensitive_post_parameters()
@never_cache
@login_required
@require_http_methods(['GET', 'POST'])
def preview(request, pk):
    mk = _mk(pk)
    rps = _pilihan_wajib(request, mk)
    draft = request.session.get(SESSION_KEY)
    if not isinstance(draft, dict) or draft.get('user') != request.user.pk or draft.get('rps') != rps.pk:
        messages.warning(request, 'Draf AI tidak tersedia. Buat draf baru.')
        return redirect('obe:rps_pertemuan', pk=pk)
    if request.method == 'POST' and 'batal' in request.POST:
        request.session.pop(SESSION_KEY, None)
        return redirect('obe:rps_pertemuan', pk=pk)
    rows = draft['rows']
    error = None
    if request.method == 'POST':
        try:
            ids = {r['id'] for r in rows}
            edited = []
            for row in rows:
                values = {'id': row['id']}
                for field in ai_rps.FIELDS:
                    items = request.POST.getlist(f'{field}_{row["id"]}')
                    if len(items) != 1:
                        raise ValidationError('Semua rincian harus dikirim tepat satu kali.')
                    values[field] = items[0]
                edited.append(values)
            rows = edited
            ai_rps.simpan(rps, rows, ids, draft['snapshot'])
            request.session.pop(SESSION_KEY, None)
            messages.success(request, 'Rincian pertemuan disimpan.')
            return redirect('obe:rps_pertemuan', pk=pk)
        except ValidationError as e:
            error = '; '.join(e.messages)
        except Exception:
            error = 'Rincian tidak dapat disimpan. Coba lagi.'
    display = [{'nomor': draft['nomor'].get(str(r['id']), ''), **r} for r in rows]
    return render(request, 'obe/rps/ai_rps_preview.html', {'mk': mk, 'rps': rps, 'rows': display, 'error': error}, status=400 if error else 200)
