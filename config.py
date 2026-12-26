import os
import secrets

from dotenv import load_dotenv

# Memuat konfigurasi dari file .env di folder utama project.
load_dotenv()


class Config:
    """Pusat konfigurasi aplikasi FixPoint."""

    # Konfigurasi Flask
    # Secret key dari .env; bila kosong/masih contoh, buat acak per jalan
    # supaya tidak memakai kunci yang diketahui publik.
    _secret = os.getenv("SECRET_KEY", "").strip()
    SECRET_KEY = _secret if _secret and _secret != "ganti_dengan_random_secret" \
        else secrets.token_hex(32)
    # Debug mati secara bawaan; nyalakan hanya saat mengembangkan
    # lewat FLASK_DEBUG=true di .env.
    DEBUG = os.getenv("FLASK_DEBUG", "false").strip().lower() in ("1", "true", "yes", "on")
    # 0.0.0.0 = bisa diakses perangkat lain di WiFi yang sama (HP, dll).
    # Ganti ke 127.0.0.1 di .env bila hanya ingin dibuka dari laptop ini.
    HOST = os.getenv("FLASK_HOST", "0.0.0.0")
    PORT = int(os.getenv("FLASK_PORT", "5000"))

    # Konfigurasi MySQL
    DB_HOST = os.getenv("DB_HOST", "localhost")
    DB_USER = os.getenv("DB_USER", "root")
    DB_PASSWORD = os.getenv("DB_PASSWORD", "")
    DB_NAME = os.getenv("DB_NAME", "db_fixpoint_web")
    DB_PORT = int(os.getenv("DB_PORT", "3306"))
