"""Bantuan AI: POST sadar biaya, data pengguna diminimalkan, draft per sesi server."""
import json
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ImproperlyConfigured, ValidationError
from django.http import HttpResponse, JsonResponse
from django.views.decorators.debug import sensitive_post_parameters
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST, require_http_methods
from .models import AIConfiguration, MataKuliah
from .services import ai_plan, ai_provider

from .ai_config_forms import MODELS as MODEL

def _context(user):
    obj=AIConfiguration.objects.filter(user=user).first()
    if not obj or not obj.encrypted_api_key: raise ValidationError('Atur API key terlebih dahulu di Pengaturan AI.')
    if obj.provider not in MODEL or obj.model not in MODEL[obj.provider]: raise ValidationError('Pilih penyedia dan model yang tersedia pada Pengaturan AI.')
    try: key=obj.get_api_key(user)
    except ImproperlyConfigured: raise ValidationError('Kunci enkripsi AI server tidak tersedia atau tidak valid.') from None
    return obj, {obj.provider:{'api_key':key,'models':MODEL[obj.provider]}}

def _inputs(mk):
    cpl=[{'kode':r.cpl.kode,'deskripsi':r.cpl.deskripsi} for r in mk.rencana_cpl.select_related('cpl').order_by('cpl__kode')]
    return {'kode':mk.kode,'nama':mk.nama,'sks':mk.sks,'deskripsi':mk.deskripsi},cpl

def tersedia(mk):
    try:
        ai_plan._pastikan_kosong(mk)
        return not mk.pertemuan.exclude(nomor__in=range(1, 17)).exists()
    except ValidationError:
        return False

def _errors(e):
    return '; '.join(e.messages) if isinstance(e,ValidationError) else str(e)

@never_cache
@login_required
@require_POST
def deskripsi(request, pk):
    mk=get_object_or_404(MataKuliah,pk=pk)
    if request.POST.get('setuju')!='1': return JsonResponse({'error':'Persetujuan pengiriman data diperlukan.'},status=400)
    try:
        conf, cfg=_context(request.user); meta,cpl=_inputs(mk)
        if not cpl: raise ValidationError('Mata kuliah belum memiliki CPL yang direncanakan.')
        value=ai_provider.buat_deskripsi(conf.provider,conf.model,meta,cpl,config=cfg)
        return JsonResponse({'deskripsi':value})
    except (ValidationError,ai_provider.AIProviderError) as e: return JsonResponse({'error':_errors(e)},status=400)

@never_cache
@login_required
@require_POST
def generate(request,pk):
    mk=get_object_or_404(MataKuliah,pk=pk)
    if request.POST.get('setuju')!='1': return HttpResponse('Persetujuan pengiriman data diperlukan.',status=400)
    try:
        ai_plan._pastikan_kosong(mk)
        conf,cfg=_context(request.user); meta,cpl=_inputs(mk)
        if not mk.deskripsi.strip(): raise ValidationError('Simpan deskripsi mata kuliah sebelum membuat rencana.')
        result=ai_provider.buat_rencana(conf.provider,conf.model,meta,cpl,config=cfg)
        ai_plan.validasi_rencana(mk,result)
        # Default database session backend; no API key is stored in draft.
        request.session['ai_draft']={'user':request.user.pk,'mk':mk.pk,'data':result}
        return redirect('obe:ai_preview',pk=pk)
    except (ValidationError,ai_provider.AIProviderError) as e:
        messages.error(request,_errors(e));return redirect('obe:rps_cpmk',pk=pk)

@sensitive_post_parameters("rencana")
@never_cache
@login_required
@require_http_methods(['GET','POST'])
def preview(request,pk):
    mk=get_object_or_404(MataKuliah,pk=pk)
    draft=request.session.get('ai_draft')
    if not draft or draft.get('mk')!=mk.pk or draft.get('user')!=request.user.pk:
        messages.warning(request,'Draf AI tidak tersedia. Buat draf baru.');return redirect('obe:rps_cpmk',pk=pk)
    text=json.dumps(draft['data'],ensure_ascii=False,indent=2)
    if request.method=='POST':
        if request.POST.get('batal'):
            request.session.pop('ai_draft',None);return redirect('obe:rps_cpmk',pk=pk)
        text=request.POST.get('rencana','')
        try:
            if len(text)>250000: raise ValidationError('Draf terlalu besar.')
            payload=json.loads(text)
            ai_plan.simpan_rencana(mk,payload)
        except (ValueError,TypeError,ValidationError) as e:
            error=_errors(e) if isinstance(e,ValidationError) else 'Format JSON tidak valid.'
            return render(request,'obe/rps/ai_preview.html',{'mk':mk,'text':text,'error':error},status=400)
        request.session.pop('ai_draft',None);messages.success(request,'Rencana pembelajaran disimpan.')
        return redirect('obe:rps_cpmk',pk=pk)
    return render(request,'obe/rps/ai_preview.html',{'mk':mk,'text':text})
