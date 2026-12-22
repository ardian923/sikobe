from django.urls import path

from . import views
from .ai_config_views import ai_settings
from . import ai_views, ai_rps_views

app_name = "obe"
urlpatterns = [
    path("", views.index, name="index"),
    path("mk/<int:pk>/ai/rincian/", ai_rps_views.generate, name="ai_rps_generate"),
    path("mk/<int:pk>/ai/rincian/pratinjau/", ai_rps_views.preview, name="ai_rps_preview"),
    path("mk/<int:pk>/ai/deskripsi/", ai_views.deskripsi, name="ai_deskripsi"),
    path("mk/<int:pk>/ai/buat/", ai_views.generate, name="ai_generate"),
    path("mk/<int:pk>/ai/pratinjau/", ai_views.preview, name="ai_preview"),
    path("pengaturan/ai/", ai_settings, name="ai_settings"),
    path("kosong/", views.kosong, name="kosong"),
    # kurikulum, CPL, mata kuliah
    path("kurikulum/<int:pk>/", views.kurikulum_detail, name="kurikulum"),
    path("kurikulum/<int:kurikulum_id>/cpl/tambah/", views.cpl_form, name="cpl_tambah"),
    path("cpl/<int:pk>/ubah/", views.cpl_form, name="cpl_ubah"),
    path("cpl/<int:pk>/hapus/", views.cpl_hapus, name="cpl_hapus"),
    path("kurikulum/<int:pk>/mk/", views.mk_daftar, name="mk_daftar"),
    path("kurikulum/<int:pk>/mk/template.xlsx", views.mk_template, name="mk_template"),
    path("kurikulum/<int:pk>/mk/unggah/", views.mk_unggah, name="mk_unggah"),
    path("kurikulum/<int:pk>/periode/", views.periode_daftar, name="periode_daftar"),
    path("mk/<int:pk>/rps/", views.rps_daftar, name="rps_daftar"),
    # RPS mata kuliah (tab)
    path("mk/<int:pk>/", views.rps_cpl, name="rps"),
    path("mk/<int:pk>/cpl/", views.rps_cpl, name="rps_cpl"),
    path("mk/<int:pk>/cpmk/", views.rps_cpmk, name="rps_cpmk"),
    path("mk/<int:mk_id>/cpmk/tambah/", views.cpmk_form, name="cpmk_tambah"),
    path("cpmk/<int:pk>/ubah/", views.cpmk_form, name="cpmk_ubah"),
    path("cpmk/<int:pk>/hapus/", views.cpmk_hapus, name="cpmk_hapus"),
    path("kurikulum/<int:pk>/capaian/", views.capaian_per_mahasiswa, name="capaian"),
    path("kurikulum/<int:pk>/capaian/diagnosis/", views.capaian_diagnosis, name="capaian_diagnosis"),
    path("kurikulum/<int:pk>/capaian/angkatan/", views.capaian_per_angkatan, name="capaian_angkatan"),
    path("kurikulum/<int:pk>/capaian/kelas/", views.capaian_per_kelas, name="capaian_kelas"),
    path("mk/<int:pk>/portofolio.docx", views.portofolio_unduh, name="portofolio_unduh"),
    path("mk/<int:pk>/soal/", views.rps_soal, name="rps_soal"),
    path("mk/<int:pk>/hasil/", views.rps_hasil, name="rps_hasil"),
    path("mk/<int:pk>/penilaian/", views.rps_penilaian, name="rps_penilaian"),
    path("mk/<int:pk>/pertemuan/", views.rps_pertemuan, name="rps_pertemuan"),
    path("mk/<int:pk>/rps.docx", views.rps_unduh, name="rps_unduh"),
    path("mk/<int:pk>/eldiru.mbz", views.eldiru_unduh, name="eldiru_unduh"),
    path("mk/<int:pk>/pertemuan/atur/", views.pertemuan_atur, name="pertemuan_atur"),
    path("mk/<int:pk>/pertemuan/ringkasan/", views.pertemuan_ringkasan, name="pertemuan_ringkasan"),
    path("pertemuan/<int:pk>/simpan/", views.pertemuan_simpan, name="pertemuan_simpan"),
    path("mk/<int:pk>/kelas/", views.kelas_daftar, name="kelas_daftar"),
    path("kelas/<int:pk>/", views.kelas_detail, name="kelas"),
    path("kelas/<int:pk>/template.xlsx", views.kelas_template, name="kelas_template"),
    path("kelas/<int:pk>/unggah/", views.kelas_unggah, name="kelas_unggah"),
    path("kelas/<int:pk>/pratinjau/", views.kelas_pratinjau, name="kelas_pratinjau"),
    path("kelas/<int:pk>/simpan/", views.kelas_simpan, name="kelas_simpan"),
    path("kelas/<int:pk>/batal/", views.kelas_batal, name="kelas_batal"),
    path("mk/<int:pk>/sub/", views.rps_sub, name="rps_sub"),
    path("mk/<int:mk_id>/sub/tambah/", views.sub_form, name="sub_tambah"),
    path("sub/<int:pk>/ubah/", views.sub_form, name="sub_ubah"),
    path("sub/<int:pk>/hapus/", views.sub_hapus, name="sub_hapus"),
]
