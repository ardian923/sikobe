from django import forms
from django.core.validators import RegexValidator

from .models import CPL, CPMK, SDGs, Kelas, Kurikulum, MataKuliah, RencanaCPLMK, SubCPMK


def _gaya(form):
    for f in form.fields.values():
        w = f.widget
        if isinstance(w, forms.Textarea):
            w.attrs.update({"class": "textarea textarea-bordered w-full"})
            w.attrs.setdefault("rows", 2)
        elif isinstance(w, forms.Select):
            w.attrs.update({"class": "select select-bordered w-full"})
        else:
            w.attrs.update({"class": "input input-bordered w-full"})


class _Dasar(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _gaya(self)


class KurikulumForm(_Dasar):
    class Meta:
        model = Kurikulum
        fields = ["prodi", "tahun_mulai"]
        labels = {"tahun_mulai": "ID kurikulum (tahun mulai berlaku)"}

    def clean(self):
        data = super().clean()
        if data.get("prodi") and data.get("tahun_mulai") and Kurikulum.objects.filter(
                prodi=data["prodi"], tahun_mulai=data["tahun_mulai"]).exists():
            raise forms.ValidationError("Kurikulum untuk tahun ini sudah ada pada prodi tersebut.")
        return data


class SDGsField(forms.ModelChoiceField):
    def label_from_instance(self, obj):
        teks = obj.deskripsi if len(obj.deskripsi) <= 90 else obj.deskripsi[:87] + "..."
        return f"{obj.kode} - {teks}"


class CPLForm(_Dasar):
    class Meta:
        model = CPL
        fields = ["kode", "deskripsi", "sdgs"]
        field_classes = {"sdgs": SDGsField}
        labels = {"sdgs": "SDGs yang didukung (opsional)"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["sdgs"].empty_label = "- tidak dipetakan -"
        self.fields["sdgs"].required = False

    def clean_kode(self):
        kode = self.cleaned_data["kode"].strip()
        ada = CPL.objects.filter(kurikulum=self.instance.kurikulum, kode=kode).exclude(pk=self.instance.pk)
        if ada.exists():
            raise forms.ValidationError("Kode CPL sudah dipakai pada kurikulum ini.")
        return kode


class CPMKForm(_Dasar):
    class Meta:
        model = CPMK
        fields = ["kode", "deskripsi", "cpl"]
        labels = {"cpl": "Mendukung CPL"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["cpl"].required = True
        self.fields["cpl"].queryset = CPL.objects.filter(rencana__mata_kuliah_id=self.instance.mata_kuliah_id).order_by("kode")
        self.fields["cpl"].help_text = ("Hanya CPL yang direncanakan untuk mata kuliah ini. PERINGATAN: "
            "menyimpan CPL akan menyelaraskan CPL seluruh Sub-CPMK di bawah CPMK ini, termasuk data lama yang konflik; "
            "hasil perhitungan CPL dapat berubah.")

    def save(self, commit=True):
        from django.db import transaction
        if not commit:
            return super().save(commit=False)
        with transaction.atomic():
            obj = super().save(commit=True)
            obj.sub_cpmk.exclude(cpl_id=obj.cpl_id).update(cpl_id=obj.cpl_id)
        return obj

    def clean_kode(self):
        kode = self.cleaned_data["kode"].strip()
        ada = CPMK.objects.filter(mata_kuliah=self.instance.mata_kuliah, kode=kode).exclude(pk=self.instance.pk)
        if ada.exists():
            raise forms.ValidationError("Kode CPMK sudah dipakai pada mata kuliah ini.")
        return kode


class SubCPMKForm(_Dasar):
    class Meta:
        model = SubCPMK
        fields = ["cpmk", "kode", "deskripsi"]

    def __init__(self, *args, mk, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["cpmk"].queryset = CPMK.objects.filter(mata_kuliah=mk).order_by("kode")
        self.fields["cpmk"].help_text = "CPL Sub-CPMK mengikuti CPL CPMK."

    def clean_cpmk(self):
        cpmk = self.cleaned_data["cpmk"]
        if not cpmk.cpl_id:
            raise forms.ValidationError("Petakan CPL pada CPMK terlebih dahulu.")
        if not RencanaCPLMK.objects.filter(cpl_id=cpmk.cpl_id, mata_kuliah_id=cpmk.mata_kuliah_id).exists():
            raise forms.ValidationError("CPL CPMK tidak ada dalam rencana mata kuliah. Perbaiki pemetaan CPMK.")
        self.instance.cpl_id = cpmk.cpl_id
        return cpmk

    def clean(self):
        data = super().clean()
        cpmk, kode = data.get("cpmk"), data.get("kode")
        if cpmk and kode and SubCPMK.objects.filter(cpmk=cpmk, kode=kode.strip()).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("Kode Sub-CPMK sudah dipakai pada CPMK ini.")
        return data


class KelasForm(_Dasar):
    class Meta:
        model = Kelas
        fields = ["periode", "nama_kelas"]
        help_texts = {"periode": "4 digit tahun + 1 digit semester, contoh 20232"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["periode"].validators.append(
            RegexValidator(r"^\d{4}[123]$", "Format periode: tahun + semester, contoh 20232."))

    def clean(self):
        data = super().clean()
        if data.get("periode") and data.get("nama_kelas") and Kelas.objects.filter(
                mata_kuliah=self.instance.mata_kuliah, periode=data["periode"],
                nama_kelas=data["nama_kelas"].strip()).exists():
            raise forms.ValidationError("Kelas ini sudah ada pada periode tersebut.")
        return data


class DeskripsiMKForm(_Dasar):
    class Meta:
        model = MataKuliah
        fields = ["deskripsi"]
        labels = {"deskripsi": "Deskripsi mata kuliah"}
        widgets = {"deskripsi": forms.Textarea(attrs={"rows": 5})}
