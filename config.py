import os
from datetime import timedelta

from dotenv import load_dotenv

# Memuat konfigurasi dari file .env di folder utama project.
load_dotenv()

from keamanan import secret_efektif  # noqa: E402


def _bool_env(nama, bawaan):
    nilai = os.getenv(nama)
    if nilai is None:
        return bawaan
    return nilai.strip().lower() in ("1", "true", "yes", "on")


# Di Railway aplikasi selalu di belakang HTTPS. Di laptop, cookie
# Secure hanya dimatikan saat mode debug lokal (http), atau bila
# SESSION_COOKIE_SECURE=false diisi eksplisit untuk pengembangan
# http di jaringan lokal. Jangan matikan di server publik.
_DI_RAILWAY = bool(os.getenv("RAILWAY_ENVIRONMENT")
                   or os.getenv("RAILWAY_PUBLIC_DOMAIN")
                   or os.getenv("RAILWAY_PROJECT_ID"))
_DEBUG = _bool_env("FLASK_DEBUG", False)
_COOKIE_SECURE_BAWAAN = True if _DI_RAILWAY or not _DEBUG else False


class Config:
    """Pusat konfigurasi aplikasi FixPoint."""

    # Secret key dari env. Nilai kosong, contoh (termasuk berawalan
    # "ganti_"), atau lebih pendek dari 32 karakter ditolak dan
    # diganti acak per proses oleh keamanan.py. Pasang secret
    # acak panjang dan stabil di env (lihat .env.example): mengganti
    # SECRET_KEY membuat semua sesi logout dan pola kunci terenkripsi
    # tidak terbaca, kecuali POLA_KUNCI_ENCRYPTION_KEY diisi terpisah.
    SECRET_KEY = secret_efektif()
    # Debug mati secara bawaan; nyalakan hanya saat mengembangkan
    # lewat FLASK_DEBUG=true di .env.
    DEBUG = _DEBUG
    # Bawaan hanya dari laptop ini. Isi FLASK_HOST=0.0.0.0 di .env
    # bila memang ingin dibuka dari perangkat lain di WiFi yang sama;
    # siapa pun di jaringan itu lalu bisa mencapai halaman login.
    HOST = os.getenv("FLASK_HOST", "127.0.0.1")
    PORT = int(os.getenv("FLASK_PORT", "5000"))
    # Header X-Forwarded-* hanya dipercaya bila aplikasi benar-benar
    # di belakang proxy tepercaya (Railway, atau TRUST_PROXY=true
    # untuk proxy sendiri). Tanpa itu, klien yang terhubung langsung
    # bisa memalsukan IP (melewati rate limit) dan host (meracuni
    # tautan QR/WhatsApp yang dibuat aplikasi).
    TRUST_PROXY = _bool_env("TRUST_PROXY", _DI_RAILWAY)

    # Cookie sesi: hanya lewat HTTPS (kecuali dev lokal di atas),
    # tidak bisa dibaca JavaScript, SameSite=Lax, umur maksimal 12 jam.
    SESSION_COOKIE_SECURE = _bool_env(
        "SESSION_COOKIE_SECURE", _COOKIE_SECURE_BAWAAN)
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    PERMANENT_SESSION_LIFETIME = timedelta(hours=12)
    SESSION_REFRESH_EACH_REQUEST = False

    # Konfigurasi MySQL
    DB_HOST = os.getenv("DB_HOST", "localhost")
    DB_USER = os.getenv("DB_USER", "root")
    DB_PASSWORD = os.getenv("DB_PASSWORD", "")
    DB_NAME = os.getenv("DB_NAME", "db_fixpoint_web")
    DB_PORT = int(os.getenv("DB_PORT", "3306"))
