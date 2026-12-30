"""Keamanan FixPoint: secret, rate limit, enkripsi pola kunci, foto.

Semua state rate limit disimpan di database (tabel percobaan_akses)
supaya tidak reset saat worker/restart dan konsisten antar worker.
Kunci percobaan disimpan sebagai hash SHA-256, bukan IP/username
mentah. Pola kunci dienkripsi AES-256-GCM dengan kunci turunan
POLA_KUNCI_ENCRYPTION_KEY (bila diisi) atau SECRET_KEY.
"""
import base64
import hashlib
import hmac
import logging
import os
import secrets
from datetime import datetime, timedelta, timezone


logger = logging.getLogger("fixpoint.keamanan")

# Nilai contoh/lemah yang tidak boleh dipakai sebagai SECRET_KEY,
# termasuk semua nilai yang pernah muncul di .env.example/README.
SECRET_CONTOH = {
    "secret", "secretkey", "secret-key", "changeme", "change-me",
    "ganti_dengan_random_secret", "ganti_dengan_teks_acak_yang_panjang",
    "ganti-dengan-secret-acak", "fixpoint", "password", "admin",
    "development", "dev-secret", "flask-secret",
}
PANJANG_SECRET_MINIMAL = 32


def secret_lemah(nilai):
    """True bila nilai kosong, contoh, berawalan ganti_, atau pendek."""
    teks = (nilai or "").strip()
    if len(teks) < PANJANG_SECRET_MINIMAL:
        return True
    rendah = teks.lower()
    if rendah.startswith("ganti_") or rendah.startswith("ganti-"):
        return True
    if rendah in SECRET_CONTOH:
        return True
    # Satu karakter berulang atau variasi sangat rendah bukan acak.
    if len(set(teks)) < 8:
        return True
    return False


_secret_efektif = None


def secret_efektif():
    """SECRET_KEY yang benar-benar dipakai proses ini.

    Nilai env yang kuat dipakai apa adanya. Nilai kosong/contoh/lemah
    diganti acak per proses (sesi dan pola kunci terenkripsi tidak
    bertahan antar restart sampai SECRET_KEY kuat dipasang di env).
    """
    global _secret_efektif
    if _secret_efektif is None:
        dari_env = os.getenv("SECRET_KEY", "").strip()
        if secret_lemah(dari_env):
            if dari_env:
                logger.warning(
                    "SECRET_KEY di env kosong/contoh/terlalu lemah dan "
                    "diabaikan. Pasang secret acak minimal 32 karakter.")
            _secret_efektif = secrets.token_hex(32)
        else:
            _secret_efektif = dari_env
    return _secret_efektif


# --- Enkripsi pola kunci (AES-256-GCM, format berpenanda versi) -----------

AWALAN_POLAKUNCI = "v1:"


def _kunci_pola():
    bahan = os.getenv("POLA_KUNCI_ENCRYPTION_KEY", "").strip()
    if bahan and secret_lemah(bahan):
        logger.warning(
            "POLA_KUNCI_ENCRYPTION_KEY terlalu lemah dan diabaikan; "
            "memakai turunan SECRET_KEY.")
        bahan = ""
    if not bahan:
        bahan = secret_efektif()
    return hashlib.sha256(
        ("fixpoint-pola-kunci-v1:" + bahan).encode("utf-8")).digest()


def enkripsi_pola_kunci(pola):
    """'0,1,2,5' -> 'v1:<base64 nonce+ciphertext>'. None tetap None."""
    if not pola:
        return None
    if str(pola).startswith(AWALAN_POLAKUNCI):
        return pola
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    nonce = os.urandom(12)
    ciphertext = AESGCM(_kunci_pola()).encrypt(
        nonce, str(pola).encode("utf-8"), b"fixpoint-pola-kunci")
    return AWALAN_POLAKUNCI + base64.urlsafe_b64encode(
        nonce + ciphertext).decode("ascii")


def dekripsi_pola_kunci(nilai):
    """Baca pola tersimpan. Plaintext lama tetap terbaca.

    Mengembalikan None bila nilai terenkripsi tidak bisa dibuka
    (mis. SECRET_KEY/kunci pola sudah diganti), supaya halaman
    tidak error dan pola tidak tampil setengah.
    """
    if not nilai:
        return None
    teks = str(nilai)
    if not teks.startswith(AWALAN_POLAKUNCI):
        return teks  # data lama sebelum enkripsi
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        mentah = base64.urlsafe_b64decode(
            teks[len(AWALAN_POLAKUNCI):].encode("ascii"))
        nonce, ciphertext = mentah[:12], mentah[12:]
        hasil = AESGCM(_kunci_pola()).decrypt(
            nonce, ciphertext, b"fixpoint-pola-kunci")
        return hasil.decode("utf-8")
    except Exception:
        logger.warning(
            "Pola kunci terenkripsi tidak bisa dibuka. Periksa apakah "
            "SECRET_KEY atau POLA_KUNCI_ENCRYPTION_KEY berubah.")
        return None


# --- Token cek nota (tautan QR/WhatsApp) ----------------------------------

def token_cek_nota(id_servis):
    """Token bearer untuk tautan cek nota satu transaksi.

    HMAC dari SECRET_KEY efektif, jadi tidak perlu kolom baru dan
    tidak bisa ditebak dari nomor nota yang berurutan. Mengganti
    SECRET_KEY membuat tautan lama tidak berlaku; pelanggan tetap
    bisa cek manual dengan nomor nota + nomor telepon.
    """
    return hmac.new(
        secret_efektif().encode("utf-8"),
        f"fixpoint-cek-nota-v1:{id_servis}".encode("utf-8"),
        hashlib.sha256).hexdigest()[:32]


def token_cek_nota_valid(id_servis, token):
    if not id_servis or not token:
        return False
    return secrets.compare_digest(token_cek_nota(id_servis), str(token))


# --- Rate limit berbasis database -----------------------------------------

# jenis -> (maks gagal, jendela menit)
BATAS_PERCOBAAN = {
    "login": (5, 15),        # per IP + username
    "login_ip": (20, 15),    # per IP saja, anti ganti-ganti username
    "cek_nota": (10, 15),    # per IP + nomor nota
    "cek_nota_ip": (30, 15),  # per IP saja
    # Per nomor nota dari IP mana pun: menahan tebakan nomor telepon
    # terdistribusi. Pelanggan sah tetap bisa masuk lewat tautan
    # bertoken dari QR/WhatsApp, yang tidak kena batas ini.
    "cek_nota_global": (20, 15),
    "backup": (5, 15),       # konfirmasi password backup per IP + admin
    "setup": (5, 15),        # pembuatan admin pertama per IP
}

_tabel_siap = False


def _sekarang():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _hash_kunci(jenis, ip, identitas):
    bahan = f"{jenis}|{ip or '-'}|{(identitas or '').strip().lower()}"
    return hashlib.sha256(bahan.encode("utf-8")).hexdigest()


def _pastikan_tabel(cursor):
    global _tabel_siap
    if _tabel_siap:
        return
    cursor.execute(
        """CREATE TABLE IF NOT EXISTS percobaan_akses (
            id_percobaan INT AUTO_INCREMENT PRIMARY KEY,
            jenis VARCHAR(32) NOT NULL,
            kunci_hash CHAR(64) NOT NULL,
            waktu DATETIME NOT NULL
        )""")
    try:
        cursor.execute(
            "CREATE INDEX idx_percobaan_akses_kunci "
            "ON percobaan_akses (jenis, kunci_hash, waktu)")
    except Exception:
        pass  # indeks sudah ada (MySQL tidak punya IF NOT EXISTS di sini)
    _tabel_siap = True


def percobaan_terkunci(jenis, ip, identitas):
    """True bila kegagalan dalam jendela sudah mencapai batas.

    Gagal memeriksa (database bermasalah) tidak mengunci pengguna:
    login/cek nota sendiri akan gagal di query berikutnya bila
    database memang mati.
    """
    maks, menit = BATAS_PERCOBAAN[jenis]
    from connection import get_connection
    conn = get_connection()
    if conn is None:
        return False
    cursor = None
    try:
        cursor = conn.cursor(dictionary=True)
        _pastikan_tabel(cursor)
        conn.commit()
        batas_waktu = (_sekarang() - timedelta(minutes=menit)).strftime(
            "%Y-%m-%d %H:%M:%S")
        cursor.execute(
            """SELECT COUNT(*) AS jumlah FROM percobaan_akses
               WHERE jenis = %s AND kunci_hash = %s AND waktu >= %s""",
            (jenis, _hash_kunci(jenis, ip, identitas), batas_waktu))
        baris = cursor.fetchone()
        return bool(baris and baris["jumlah"] >= maks)
    except Exception as error:
        logger.warning("Gagal memeriksa rate limit %s: %s", jenis, error)
        try:
            conn.rollback()
        except Exception:
            pass
        return False
    finally:
        if cursor is not None:
            cursor.close()
        conn.close()


def catat_percobaan_gagal(jenis, ip, identitas):
    from connection import get_connection
    conn = get_connection()
    if conn is None:
        return
    cursor = None
    try:
        cursor = conn.cursor(dictionary=True)
        _pastikan_tabel(cursor)
        sekarang = _sekarang()
        cursor.execute(
            """INSERT INTO percobaan_akses (jenis, kunci_hash, waktu)
               VALUES (%s, %s, %s)""",
            (jenis, _hash_kunci(jenis, ip, identitas),
             sekarang.strftime("%Y-%m-%d %H:%M:%S")))
        # Bersihkan catatan lama supaya tabel tidak tumbuh tanpa batas.
        cursor.execute(
            "DELETE FROM percobaan_akses WHERE waktu < %s",
            ((sekarang - timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S"),))
        conn.commit()
    except Exception as error:
        logger.warning("Gagal mencatat percobaan %s: %s", jenis, error)
        try:
            conn.rollback()
        except Exception:
            pass
    finally:
        if cursor is not None:
            cursor.close()
        conn.close()


def bersihkan_percobaan(jenis, ip, identitas):
    """Hapus catatan gagal setelah berhasil (mis. login benar)."""
    from connection import get_connection
    conn = get_connection()
    if conn is None:
        return
    cursor = None
    try:
        cursor = conn.cursor(dictionary=True)
        _pastikan_tabel(cursor)
        cursor.execute(
            """DELETE FROM percobaan_akses
               WHERE jenis = %s AND kunci_hash = %s""",
            (jenis, _hash_kunci(jenis, ip, identitas)))
        conn.commit()
    except Exception as error:
        logger.warning("Gagal membersihkan rate limit %s: %s", jenis, error)
        try:
            conn.rollback()
        except Exception:
            pass
    finally:
        if cursor is not None:
            cursor.close()
        conn.close()


# --- Validasi foto berdasarkan magic bytes --------------------------------

def jenis_gambar(isi):
    """Deteksi format dari magic bytes: 'jpg', 'png', 'webp', atau None."""
    if isi[:3] == b"\xff\xd8\xff":
        return "jpg"
    if isi[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if len(isi) >= 12 and isi[:4] == b"RIFF" and isi[8:12] == b"WEBP":
        return "webp"
    return None
