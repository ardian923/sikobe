from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
SECRET_KEY = "ganti-ini-di-produksi"
DEBUG = True
ALLOWED_HOSTS: list = []

INSTALLED_APPS = [
    "django.contrib.admin", "django.contrib.auth", "django.contrib.contenttypes",
    "django.contrib.sessions", "django.contrib.messages", "django.contrib.staticfiles",
    "django_htmx", "obe",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "django_htmx.middleware.HtmxMiddleware",
]
ROOT_URLCONF = "config.urls"
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [], "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
    ]},
}]
WSGI_APPLICATION = "config.wsgi.application"
DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "db.sqlite3"}}
LANGUAGE_CODE = "id"
TIME_ZONE = "Asia/Jakarta"
USE_I18N = True
USE_TZ = True
STATIC_URL = "static/"
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Kop dokumen RPS (ubah sesuai institusi)
NAMA_KEMENTERIAN = "Kementerian Pendidikan Tinggi, Sains, dan Teknologi"
NAMA_UNIVERSITAS = "Universitas .........."

# Kop soal ujian pada ekspor Eldiru (.mbz); contoh Unsoed, ubah sesuai institusi
KOP_UJIAN = {
    "kementerian": "KEMENTERIAN PENDIDIKAN TINGGI, SAINS, DAN TEKNOLOGI",
    "universitas": "UNIVERSITAS JENDERAL SOEDIRMAN",
    "alamat": "Jalan dr. Soeparno 61 Karangwangkal -Purwokerto Kode Pos. 53123 Telepon (0281) 638791 Faksimile (0281) 638791",
    "kontak": "Email : faperta@unsoed.ac.id Laman: http://faperta.unsoed.ac.id",
}
