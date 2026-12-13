"""Enkripsi kunci AI; tidak ada fallback jika konfigurasi server salah."""
import os

from cryptography.fernet import Fernet, InvalidToken
from django.core.exceptions import ImproperlyConfigured


def _fernet():
    key = os.environ.get("OBE_AI_ENCRYPTION_KEY")
    if not key:
        raise ImproperlyConfigured("OBE_AI_ENCRYPTION_KEY belum dikonfigurasi.")
    try:
        return Fernet(key.encode("ascii"))
    except (ValueError, TypeError, UnicodeEncodeError):
        raise ImproperlyConfigured("OBE_AI_ENCRYPTION_KEY tidak valid.") from None


def encrypt_api_key(value):
    return _fernet().encrypt(value.encode("utf-8")).decode("ascii")


def decrypt_api_key(value):
    try:
        return _fernet().decrypt(value.encode("ascii")).decode("utf-8")
    except (InvalidToken, ValueError, UnicodeError):
        raise ImproperlyConfigured("Kunci API tidak dapat didekripsi; periksa kunci enkripsi server.") from None
