from django.contrib import admin
from django.db.models import Model

from . import models


@admin.register(models.SDGs)
class SDGsAdmin(admin.ModelAdmin):
    list_display = ("kode", "deskripsi")
    search_fields = ("kode", "deskripsi")


for _nama in dir(models):
    _obj = getattr(models, _nama)
    if _obj is not models.AIConfiguration and isinstance(_obj, type) and issubclass(_obj, Model) and _obj.__module__ == models.__name__:
        if not admin.site.is_registered(_obj):
            admin.site.register(_obj)
