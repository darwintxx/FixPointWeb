"""QR cek status servis untuk nota, detail transaksi, dan struk thermal.

QR mengarah ke halaman publik /cek-nota dengan nomor nota dan token
bearer (?nota=<id>&token=<hmac>): pemegang nota/tautan WhatsApp bisa
langsung melihat statusnya, tanpa token orang lain harus menebak
nomor telepon terdaftar (dan kena rate limit per nomor nota).
Token diturunkan dari SECRET_KEY (keamanan.token_cek_nota), jadi
tidak bisa dibuat dari nomor nota yang berurutan.

URL absolut dibangun dari request.url_root. Di belakang proxy Railway
skema dan host aslinya dipulihkan ProxyFix di app.py, jadi URL yang
tercetak memakai https dan domain publik, bukan alamat internal.
"""
import base64
from io import BytesIO

from keamanan import token_cek_nota


def url_cek_nota(id_servis):
    """URL absolut halaman cek nota bertoken untuk satu transaksi."""
    from flask import request, url_for

    return request.url_root.rstrip("/") + url_for(
        "nota.cek", nota=id_servis, token=token_cek_nota(id_servis))


def qr_svg_data_uri(teks):
    """Render QR sebagai data URI SVG, tanpa file sementara.

    Mengembalikan None bila library segno belum terpasang, supaya
    halaman tetap tampil dengan tautan teks sebagai cadangan.
    """
    try:
        import segno
    except ImportError:
        print("Library segno belum terpasang, QR cek status tidak dibuat.")
        return None
    try:
        kode = segno.make(teks, error="m")
        keluaran = BytesIO()
        kode.save(
            keluaran, kind="svg", scale=6, border=2,
            dark="#0f172a", light="#ffffff",
        )
    except Exception as error:
        print(f"Gagal membuat QR cek status: {error}")
        return None
    return "data:image/svg+xml;base64," + base64.b64encode(
        keluaran.getvalue()).decode("ascii")


def qr_cek_nota(id_servis):
    """Pasangan (url, data_uri) QR cek status untuk satu transaksi."""
    url = url_cek_nota(id_servis)
    return url, qr_svg_data_uri(url)
