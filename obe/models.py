"""Model data aplikasi OBE (sesuai ERD A1, A2, dan B).

Yang TIDAK disimpan karena dihitung (lihat services/bobot.py): jumlah pertemuan Sub-CPMK,
semua bobot, nilai Sub-CPMK/CPMK/CPL, dan capaian.
"""
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models.functions import Substr

from .services.angkatan import tahun_angkatan
from .services.sdgs import nomor_sdgs

PERSEN = [MinValueValidator(Decimal("0")), MaxValueValidator(Decimal("100"))]


class JenisAsesmen(models.TextChoices):  # 6 jenis tetap
    AKTIVITAS = "aktivitas", "Aktivitas partisipatif"
    PROYEK = "proyek", "Hasil Proyek"
    TUGAS = "tugas", "Tugas"
    QUIZ = "quiz", "Quiz"
    UTS = "uts", "UTS"
    UAS = "uas", "UAS"


# ------------------------------------------------------------ A1. Kurikulum
class Prodi(models.Model):
    kode = models.CharField("kode prodi", max_length=20, primary_key=True)
    nama = models.CharField(max_length=150)
    nama_fakultas = models.CharField(max_length=150, blank=True)  # untuk kop dokumen soal
    logo = models.FileField(upload_to="logo/", blank=True)
    ambang_sub_cpmk = models.DecimalField(max_digits=5, decimal_places=2, default=56, validators=PERSEN)
    ambang_cpl = models.DecimalField(max_digits=5, decimal_places=2, default=56, validators=PERSEN)

    def __str__(self):
        return self.nama


class Kurikulum(models.Model):
    prodi = models.ForeignKey(Prodi, on_delete=models.CASCADE, related_name="kurikulum")
    tahun_mulai = models.PositiveSmallIntegerField()  # ID kurikulum, mis. 2023

    class Meta:
        constraints = [models.UniqueConstraint(fields=["prodi", "tahun_mulai"], name="uniq_kurikulum_prodi_tahun")]
        ordering = ["-tahun_mulai"]

    @property
    def nama(self):
        return f"Kurikulum {self.tahun_mulai}"

    def __str__(self):
        return self.nama


class SDGs(models.Model):
    """Sustainable Development Goals; diisi admin. Tiap CPL mendukung paling banyak satu SDGs."""
    kode = models.CharField("Kode SDGs", max_length=20, unique=True)  # mis. "SDGs 01"
    deskripsi = models.TextField("Deskripsi SDGs")

    class Meta:
        ordering = ["kode"]
        verbose_name = "SDGs"
        verbose_name_plural = "SDGs"

    @property
    def nomor(self):
        return nomor_sdgs(self.kode)

    def __str__(self):
        return self.kode


class CPL(models.Model):
    kurikulum = models.ForeignKey(Kurikulum, on_delete=models.CASCADE, related_name="cpl")
    kode = models.CharField(max_length=20)  # CPL-01
    deskripsi = models.TextField()
    sdgs = models.ForeignKey(SDGs, null=True, blank=True, on_delete=models.PROTECT, related_name="cpl",
                             verbose_name="SDGs yang didukung")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["kurikulum", "kode"], name="uniq_cpl_kurikulum_kode")]
        ordering = ["kode"]

    def __str__(self):
        return self.kode


class MataKuliah(models.Model):
    class Jenis(models.TextChoices):
        WAJIB = "W", "Wajib"
        PILIHAN = "P", "Pilihan"

    kurikulum = models.ForeignKey(Kurikulum, on_delete=models.CASCADE, related_name="mata_kuliah")
    kode = models.CharField(max_length=20)
    nama = models.CharField(max_length=150)
    sks = models.PositiveSmallIntegerField()
    jenis = models.CharField(max_length=1, choices=Jenis.choices, default=Jenis.WAJIB)
    deskripsi = models.TextField("deskripsi mata kuliah", blank=True, default="")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["kurikulum", "kode"], name="uniq_mk_kurikulum_kode")]
        ordering = ["kode"]

    def __str__(self):
        return f"{self.kode} {self.nama}"


class RencanaCPLMK(models.Model):
    """Rencana tingkat kurikulum: CPL mana dibebankan ke mata kuliah mana (dari Excel)."""
    cpl = models.ForeignKey(CPL, on_delete=models.CASCADE, related_name="rencana")
    mata_kuliah = models.ForeignKey(MataKuliah, on_delete=models.CASCADE, related_name="rencana_cpl")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["cpl", "mata_kuliah"], name="uniq_rencana_cpl_mk")]

    def clean(self):
        if not (self.cpl_id and self.mata_kuliah_id):
            return
        if self.cpl.kurikulum_id != self.mata_kuliah.kurikulum_id:
            raise ValidationError("CPL dan mata kuliah harus berasal dari kurikulum yang sama.")


# ---------------------------------------------------------------- A2. RPS
class Periode(models.Model):
    kurikulum = models.ForeignKey(Kurikulum, on_delete=models.CASCADE, related_name="periode")
    kode = models.CharField(max_length=10)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["kurikulum", "kode"], name="uniq_periode_kurikulum_kode")]
        ordering = ["-kode"]

    def __str__(self):
        return self.kode


class RPS(models.Model):
    mata_kuliah = models.ForeignKey(MataKuliah, on_delete=models.CASCADE, related_name="rps")
    periode = models.ForeignKey(Periode, on_delete=models.PROTECT, related_name="rps")
    deskripsi = models.TextField(blank=True, default="")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["mata_kuliah", "periode"], name="uniq_rps_mk_periode")]

    def clean(self):
        super().clean()
        if self.mata_kuliah_id and self.periode_id and self.mata_kuliah.kurikulum_id != self.periode.kurikulum_id:
            raise ValidationError({"periode": "Periode dan mata kuliah harus berasal dari kurikulum yang sama."})

    def save(self, *args, **kwargs):
        # Hanya invariant relasi ini, bukan validasi penuh data legacy.
        self.clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.mata_kuliah} - {self.periode}"


class CPMK(models.Model):
    """CPMK milik satu RPS; CPL dapat kosong untuk data lama."""
    rps = models.ForeignKey(RPS, on_delete=models.CASCADE, related_name="cpmk")
    cpl = models.ForeignKey(CPL, null=True, blank=True, on_delete=models.PROTECT, related_name="cpmk")
    kode = models.CharField(max_length=20)
    deskripsi = models.TextField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["rps", "kode"], name="uniq_cpmk_rps_kode")]
        ordering = ["kode"]

    def clean(self):
        if self.cpl_id and self.rps_id and not RencanaCPLMK.objects.filter(
                cpl_id=self.cpl_id, mata_kuliah_id=self.rps.mata_kuliah_id).exists():
            raise ValidationError({"cpl": "CPL ini tidak direncanakan untuk mata kuliah tersebut."})

    def __str__(self):
        return self.kode


class SubCPMK(models.Model):
    cpmk = models.ForeignKey(CPMK, on_delete=models.CASCADE, related_name="sub_cpmk")
    cpl = models.ForeignKey(CPL, on_delete=models.PROTECT, related_name="sub_cpmk")  # satu CPL per Sub-CPMK
    kode = models.CharField(max_length=20)
    deskripsi = models.TextField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["cpmk", "kode"], name="uniq_subcpmk_cpmk_kode")]
        ordering = ["kode"]

    @property
    def label(self):
        """Nama gabungan seperti 'CPMK-02.1-SubCPMK-02.1.1' (dipakai di tab Pertemuan)."""
        return f"{self.cpmk.kode}-{self.kode}"

    def clean(self):
        if not (self.cpmk_id and self.cpl_id):
            return
        if self.cpmk.cpl_id != self.cpl_id:
            raise ValidationError("CPL Sub-CPMK harus sama dengan CPL CPMK.")
        if not RencanaCPLMK.objects.filter(cpl_id=self.cpl_id, mata_kuliah_id=self.cpmk.rps.mata_kuliah_id).exists():
            raise ValidationError("CPL ini tidak direncanakan untuk mata kuliah tersebut.")

    def __str__(self):
        return self.kode


class Asesmen(models.Model):
    """Rencana asesmen satu Sub-CPMK: 1 sampai 6 jenis (UNIQUE membatasi maksimum 6);
    minimal 1 dan total persen = 100 divalidasi di services.bobot.validasi_persen."""
    sub_cpmk = models.ForeignKey(SubCPMK, on_delete=models.CASCADE, related_name="asesmen")
    jenis = models.CharField(max_length=12, choices=JenisAsesmen.choices)
    persen_dalam_sub = models.DecimalField(max_digits=5, decimal_places=2, validators=PERSEN)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["sub_cpmk", "jenis"], name="uniq_asesmen_sub_jenis")]

    def __str__(self):
        return f"{self.sub_cpmk} {self.jenis}"


class Pertemuan(models.Model):
    """Jumlah pertemuan Sub-CPMK = banyaknya baris yang dipetakan ke Sub-CPMK itu."""
    rps = models.ForeignKey(RPS, on_delete=models.CASCADE, related_name="pertemuan")
    nomor = models.PositiveSmallIntegerField()
    materi = models.CharField(max_length=255, blank=True)
    indikator = models.TextField(blank=True, default="")
    kriteria_teknik = models.TextField(blank=True, default="")
    metode_luring = models.TextField(blank=True, default="")
    aktivitas_daring = models.TextField(blank=True, default="")
    sub_cpmk = models.ForeignKey(SubCPMK, null=True, blank=True, on_delete=models.SET_NULL, related_name="pertemuan")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["rps", "nomor"], name="uniq_pertemuan_rps_nomor")]
        ordering = ["nomor"]

    def clean(self):
        if self.sub_cpmk_id and self.rps_id and self.sub_cpmk.cpmk.rps_id != self.rps_id:
            raise ValidationError("Sub-CPMK harus milik RPS yang sama.")


    def save(self, *args, **kwargs):
        # Hanya invariant relasi ini, bukan validasi penuh data legacy.
        self.clean()
        return super().save(*args, **kwargs)

class PertemuanAsesmen(models.Model):
    """Tanda x: jenis asesmen untuk pertemuan (informasi RPS, tidak memengaruhi bobot)."""
    pertemuan = models.ForeignKey(Pertemuan, on_delete=models.CASCADE, related_name="tanda_asesmen")
    asesmen = models.ForeignKey(Asesmen, on_delete=models.CASCADE, related_name="tanda_pertemuan")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["pertemuan", "asesmen"], name="uniq_pertemuan_asesmen")]

    def clean(self):
        if not (self.asesmen_id and self.pertemuan_id):
            return
        if self.asesmen.sub_cpmk_id != self.pertemuan.sub_cpmk_id:
            raise ValidationError("Asesmen harus milik Sub-CPMK pada pertemuan ini.")


    def save(self, *args, **kwargs):
        # Hanya invariant relasi ini, bukan validasi penuh data legacy.
        self.clean()
        return super().save(*args, **kwargs)

# ------------------------------------------------------------- B. Penilaian
class MahasiswaQuerySet(models.QuerySet):
    def angkatan(self, tahun: int):
        """Mahasiswa satu angkatan (karakter ke-5 dan ke-6 NIM sama dengan dua digit tahun)."""
        return self.annotate(_kode_angkatan=Substr("nim", 5, 2)).filter(_kode_angkatan=f"{tahun % 100:02d}")


class Mahasiswa(models.Model):
    nim = models.CharField(max_length=20, primary_key=True)
    nama = models.CharField(max_length=150)
    prodi = models.ForeignKey(Prodi, on_delete=models.PROTECT, related_name="mahasiswa")

    objects = MahasiswaQuerySet.as_manager()

    @property
    def tahun_angkatan(self):
        """Tahun masuk, diambil dari karakter ke-5 dan ke-6 NIM (A1C024010 -> 2024); tidak disimpan."""
        return tahun_angkatan(self.nim)

    def __str__(self):
        return f"{self.nim} {self.nama}"


class Kelas(models.Model):
    rps = models.ForeignKey(RPS, on_delete=models.CASCADE, related_name="kelas")
    nama_kelas = models.CharField(max_length=10, default="A")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["rps", "nama_kelas"], name="uniq_kelas_rps_nama")]

    def __str__(self):
        return f"{self.rps.mata_kuliah.kode} {self.rps.periode} {self.nama_kelas}"

class Pendaftaran(models.Model):
    """Penghubung many-to-many Mahasiswa-Kelas. MK yang diulang = beberapa pendaftaran;
    perhitungan memakai periode terbaru (services.bobot.terakhir_per_kunci)."""
    mahasiswa = models.ForeignKey(Mahasiswa, on_delete=models.CASCADE, related_name="pendaftaran")
    kelas = models.ForeignKey(Kelas, on_delete=models.CASCADE, related_name="pendaftaran")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["mahasiswa", "kelas"], name="uniq_pendaftaran")]


class Nilai(models.Model):
    """Skor mentah per asesmen. Skor yang tidak ada barisnya dianggap 0 saat dihitung."""
    pendaftaran = models.ForeignKey(Pendaftaran, on_delete=models.CASCADE, related_name="nilai")
    asesmen = models.ForeignKey(Asesmen, on_delete=models.CASCADE, related_name="nilai")
    skor = models.DecimalField(max_digits=5, decimal_places=2, validators=PERSEN)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["pendaftaran", "asesmen"], name="uniq_nilai")]

    def clean(self):
        if not (self.asesmen_id and self.pendaftaran_id):
            return
        if self.asesmen.sub_cpmk.cpmk.rps_id != self.pendaftaran.kelas.rps_id:
            raise ValidationError("Asesmen bukan milik RPS kelas ini.")


    def save(self, *args, **kwargs):
        # Hanya invariant relasi ini, bukan validasi penuh data legacy.
        self.clean()
        return super().save(*args, **kwargs)

class AIConfiguration(models.Model):
    """Konfigurasi pribadi; ciphertext hanya dapat dibuka dengan kunci server."""
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="ai_configuration")
    provider = models.CharField(max_length=100)
    model = models.CharField(max_length=200)
    encrypted_api_key = models.TextField(blank=True, editable=False)

    def set_api_key(self, api_key):
        from .ai_config_crypto import encrypt_api_key
        self.encrypted_api_key = encrypt_api_key(api_key)

    def get_api_key(self, user):
        """Pembacaan rahasia wajib memakai pengguna terautentikasi pemilik."""
        from django.core.exceptions import PermissionDenied
        from .ai_config_crypto import decrypt_api_key
        if not user.is_authenticated or user.pk != self.user_id:
            raise PermissionDenied
        return decrypt_api_key(self.encrypted_api_key) if self.encrypted_api_key else None

    def __str__(self):
        return f"Konfigurasi AI pengguna {self.user_id}"
