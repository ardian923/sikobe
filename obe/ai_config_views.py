from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ImproperlyConfigured
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods
from django.views.decorators.debug import sensitive_post_parameters

from .ai_config_forms import AIConfigurationForm
from .models import AIConfiguration


@sensitive_post_parameters("api_key")
@never_cache
@login_required
@require_http_methods(["GET", "POST"])
def ai_settings(request):
    instance = AIConfiguration.objects.filter(user=request.user).first() or AIConfiguration(user=request.user)
    form = AIConfigurationForm(request.POST if request.method == "POST" else None, instance=instance)
    if request.method == "POST" and form.is_valid():
        obj = form.save(commit=False)
        try:
            if form.cleaned_data["api_key"]:
                obj.set_api_key(form.cleaned_data["api_key"])
            else:
                # Jangan menyimpan perubahan jika kunci server tidak dapat membuka rahasia.
                obj.get_api_key(request.user)
        except ImproperlyConfigured:
            form.add_error(None, "Konfigurasi enkripsi AI server bermasalah. Hubungi administrator.")
        else:
            obj.save()
            messages.success(request, "Pengaturan AI disimpan.")
            return redirect("obe:ai_settings")
    return render(request, "obe/ai_settings.html", {"form": form, "has_api_key": bool(instance.encrypted_api_key)})
