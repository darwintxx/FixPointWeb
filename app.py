import secrets

from flask import (Flask, abort, flash, g, redirect, render_template,
                   request, session, url_for)
from werkzeug.middleware.proxy_fix import ProxyFix

from config import Config
from models import Pelanggan, Perangkat, Teknisi, Sparepart, TransaksiServis
from models.fitur import boleh, peran_aman
from models.migrasi import pastikan_skema
from models.pengguna import Pengguna
from routes.laporan import laporan_bp
from routes.sparepart import sparepart_bp
from routes.transaksi import transaksi_bp
from routes.teknisi import teknisi_bp
from routes.perangkat import perangkat_bp
from routes.pelanggan import pelanggan_bp
from routes.auth import auth_bp
from routes.nota import nota_bp
from routes.kasir import kasir_bp
from routes.persetujuan import persetujuan_bp

app = Flask(__name__)
app.config.from_object(Config)
# Di belakang proxy Railway, skema/host publik datang lewat header
# X-Forwarded-*. Tanpa ini request.url_root terbaca http dan domain
# internal, sehingga tautan WhatsApp dan QR cek nota salah alamat.
# x_for=1 berarti hanya satu hop proxy (Railway) yang dipercaya:
# request.remote_addr adalah IP klien menurut proxy itu, dan nilai
# X-Forwarded-For kiriman klien sendiri tidak dipercaya bebas.
# Jangan menaikkan angka ini; di produksi aplikasi hanya boleh
# dijangkau lewat proxy Railway, bukan langsung.
# ProxyFix hanya dipasang bila memang di belakang proxy tepercaya
# (Config.TRUST_PROXY). Di jaringan lokal tanpa proxy, header itu
# kiriman klien sendiri: mempercayainya membuat rate limit bisa
# dilewati dengan IP palsu dan tautan QR/WhatsApp bisa diracuni
# host palsu.
if Config.TRUST_PROXY:
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
# Batas unggahan foto kondisi unit (form foto maksimal 5 MB).
app.config["MAX_CONTENT_LENGTH"] = 6 * 1024 * 1024

app.register_blueprint(sparepart_bp)
app.register_blueprint(laporan_bp)
app.register_blueprint(transaksi_bp)
app.register_blueprint(teknisi_bp)
app.register_blueprint(perangkat_bp)
app.register_blueprint(pelanggan_bp)
app.register_blueprint(auth_bp)
app.register_blueprint(nota_bp)
app.register_blueprint(kasir_bp)
app.register_blueprint(persetujuan_bp)


@app.before_request
def siapkan_nonce_csp():
    # Nonce per request untuk script inline kecil (tema, tombol cetak).
    g.csp_nonce = secrets.token_urlsafe(16)


@app.before_request
def blokir_uploads_publik():
    # Foto unit lama di static/uploads tidak boleh dibuka langsung
    # tanpa login. Foto disajikan lewat route transaksi.lihat_foto
    # yang wajib login dan memeriksa peran.
    if request.path.startswith("/static/uploads/"):
        abort(404)


@app.after_request
def header_keamanan(respons):
    respons.headers.setdefault("X-Content-Type-Options", "nosniff")
    respons.headers.setdefault("X-Frame-Options", "DENY")
    respons.headers.setdefault("Referrer-Policy", "same-origin")
    respons.headers.setdefault(
        "Permissions-Policy",
        "camera=(), microphone=(), geolocation=(), payment=()")
    if request.is_secure:
        # HSTS hanya lewat HTTPS supaya pengembangan http lokal
        # tidak terkunci ke https oleh browser.
        respons.headers.setdefault(
            "Strict-Transport-Security",
            "max-age=31536000; includeSubDomains")
    nonce = getattr(g, "csp_nonce", "")
    # CSP: aset sendiri + Bootstrap CDN + Google Fonts yang memang
    # dipakai template. img-src data: untuk QR dan tanda tangan
    # canvas. style unsafe-inline dibutuhkan style struk thermal dan
    # atribut style lebar bar; script tetap ketat (self + nonce).
    respons.headers.setdefault(
        "Content-Security-Policy",
        "default-src 'self'; "
        f"script-src 'self' 'nonce-{nonce}'; "
        "style-src 'self' 'unsafe-inline' "
        "https://cdn.jsdelivr.net https://fonts.googleapis.com; "
        "font-src 'self' https://fonts.gstatic.com data:; "
        "img-src 'self' data: blob:; "
        "connect-src 'self'; manifest-src 'self'; "
        "object-src 'none'; base-uri 'self'; form-action 'self'; "
        "frame-ancestors 'none'")
    return respons


# --- Perlindungan CSRF sederhana untuk semua form POST ---
# Token dibuat per sesi, disisipkan sebagai input tersembunyi di form,
# dan diperiksa sebelum route POST mana pun dijalankan.
@app.before_request
def periksa_csrf():
    if request.method == "POST":
        token_sesi = session.get("csrf_token", "")
        token_form = request.form.get("csrf_token", "")
        if not token_sesi or not secrets.compare_digest(token_sesi, token_form):
            abort(400, description="Token keamanan form tidak valid. "
                                   "Muat ulang halaman lalu coba lagi.")


# Halaman yang boleh dibuka tanpa login.
ENDPOINT_PUBLIK = {"auth.login", "auth.setup", "nota.cek",
                   "persetujuan.publik", "static"}


@app.before_request
def wajib_login():
    if request.endpoint in ENDPOINT_PUBLIK or request.endpoint is None:
        return None
    if not session.get("pengguna"):
        return redirect(url_for("auth.login", next=request.full_path.rstrip("?")))
    return None


@app.before_request
def jalankan_migrasi():
    # Tabel/kolom fitur baru dibuat otomatis pada request pertama,
    # jadi pengguna cukup menimpa file patch.
    pastikan_skema()


# Endpoint -> area hak akses (lihat models/fitur.py HAK_AKSES).
AREA_ENDPOINT = {
    "dashboard": "dashboard",
    "cari": "cari",
    "transaksi.index": "transaksi_lihat",
    "transaksi.detail": "transaksi_lihat",
    "transaksi.tambah": "transaksi_kelola",
    "transaksi.edit": "transaksi_kelola",
    "transaksi.hapus": "transaksi_kelola",
    "transaksi.tambah_sparepart": "transaksi_kelola",
    "transaksi.hapus_sparepart": "transaksi_kelola",
    "transaksi.update_status": "status",
    "transaksi.tambah_pembayaran": "pembayaran",
    "transaksi.hapus_pembayaran": "pembayaran",
    "transaksi.tambah_foto": "foto",
    "transaksi.hapus_foto": "foto",
    "transaksi.lihat_foto": "foto",
    "nota.cetak": "nota_cetak",
    "nota.struk": "nota_cetak",
    "auth.pengguna": "pengguna",
    "auth.detail_pengguna": "pengguna",
    "auth.reset_password": "pengguna",
    "auth.hapus_pengguna": "pengguna",
    "auth.ubah_peran": "pengguna",
    "auth.backup_database": "backup",
    # Membuat link persetujuan sama haknya dengan mengelola transaksi;
    # halaman publiknya sendiri tanpa login (ENDPOINT_PUBLIK).
    "persetujuan.buat": "transaksi_kelola",
}
AREA_BLUEPRINT = {
    "pelanggan": "pelanggan",
    "perangkat": "perangkat",
    "teknisi": "teknisi",
    "sparepart": "sparepart",
    "laporan": "laporan",
    "kasir": "kasir",
}


@app.before_request
def periksa_peran():
    """Hak akses per peran: admin bebas, teknisi & kasir terbatas."""
    if request.endpoint in ENDPOINT_PUBLIK or request.endpoint is None:
        return None
    if not session.get("pengguna"):
        return None  # wajib_login yang menangani
    # Peran dibaca ulang dari database supaya perubahan peran langsung
    # berlaku tanpa harus login ulang; akun terhapus = sesi diakhiri.
    try:
        akun = Pengguna().cari_username(session["pengguna"])
    except Exception:
        akun = "galat"  # database bermasalah: pakai peran di sesi
    if akun is None:
        session.clear()
        flash("Akun kamu sudah tidak ada. Silakan login lagi.", "warning")
        return redirect(url_for("auth.login"))
    if akun != "galat":
        # Sesi dicabut bila password direset atau peran diganti
        # setelah login (sesi_versi di database lebih baru).
        if session.get("sesi_versi") != (akun.get("sesi_versi") or 1):
            session.clear()
            flash("Sesi kamu sudah tidak berlaku. Silakan login lagi.",
                  "warning")
            return redirect(url_for("auth.login"))
        session["peran"] = peran_aman(akun.get("peran"))
        session["nama_pengguna"] = akun.get("nama") or akun["username"]
    peran = peran_aman(session.get("peran"))
    area = AREA_ENDPOINT.get(request.endpoint) or \
        AREA_BLUEPRINT.get(request.blueprint)
    if area and not boleh(peran, area):
        flash(f"Peran {peran} tidak punya akses ke halaman itu.",
              "warning")
        return redirect(url_for("dashboard"))
    return None


@app.context_processor
def sediakan_csrf_token():
    def csrf_token():
        if "csrf_token" not in session:
            session["csrf_token"] = secrets.token_urlsafe(32)
        return session["csrf_token"]

    return {"csrf_token": csrf_token,
                "csp_nonce": getattr(g, "csp_nonce", ""),
                "peran_aktif": peran_aman(session.get("peran")),
                "boleh": lambda area: boleh(
                    peran_aman(session.get("peran")), area)}


@app.errorhandler(400)
@app.errorhandler(404)
@app.errorhandler(405)
@app.errorhandler(413)
@app.errorhandler(500)
def halaman_error(error):
    pesan = {
        400: "Permintaan tidak bisa diproses.",
        404: "Halaman yang kamu cari tidak ditemukan.",
        405: "Cara akses halaman ini tidak diizinkan.",
        413: "File terlalu besar. Maksimal 5 MB.",
        500: "Terjadi kesalahan di server. Coba lagi sebentar lagi.",
    }.get(error.code, "Terjadi kesalahan.")
    return render_template("error.html", kode=error.code, pesan=pesan), error.code


@app.route("/")
def dashboard():
    try:
        data = {
            "pelanggan": Pelanggan().jumlah(),
            "perangkat": Perangkat().jumlah(),
            "teknisi": Teknisi().jumlah(),
            "servis": TransaksiServis().jumlah(),
            "sparepart": (Sparepart().ringkasan_stok() or {}).get("total_item", 0)
        }
        return render_template("dashboard.html", data=data,
                               stok_menipis=Sparepart().menipis())
    except Exception as error:
        print(f"Gagal membuka dashboard: {error}")
        return render_template(
            "error.html", kode=500,
            pesan="Dashboard tidak bisa dibuka. Periksa koneksi database."
        ), 500


@app.route("/cari")
def cari():
    """Pencarian global dari topbar: semua modul sekaligus."""
    keyword = request.args.get("keyword", "").strip()
    if not keyword:
        return redirect(url_for("dashboard"))
    try:
        # Hasil pencarian dibatasi per modul supaya kata kunci umum
        # tidak memuat seluruh tabel ke memori/halaman.
        hasil = {
            "transaksi": TransaksiServis().semua(keyword, batas=50),
            "pelanggan": Pelanggan().semua(keyword, batas=50),
            "perangkat": Perangkat().semua(keyword, batas=50),
            "teknisi": Teknisi().semua(keyword, batas=50),
            "sparepart": Sparepart().semua(keyword, batas=50),
        }
    except Exception as error:
        print(f"Gagal mencari: {error}")
        return render_template(
            "error.html", kode=500,
            pesan="Pencarian tidak bisa dilakukan. Periksa koneksi database."
        ), 500
    total = sum(len(v) for v in hasil.values())
    return render_template("cari.html", keyword=keyword, hasil=hasil, total=total)


def _alamat_wifi():
    """IP laptop di jaringan WiFi/LAN, untuk dibuka dari HP."""
    import socket
    alamat = set()
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as soket:
            soket.connect(("8.8.8.8", 80))
            alamat.add(soket.getsockname()[0])
    except OSError:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None,
                                       socket.AF_INET):
            ip = info[4][0]
            if not ip.startswith("127."):
                alamat.add(ip)
    except OSError:
        pass
    return sorted(alamat)


if __name__ == "__main__":
    # Host/port dari config (.env): bawaan 127.0.0.1, jadi hanya
    # laptop ini yang bisa membuka. FLASK_HOST=0.0.0.0 membuka ke
    # jaringan WiFi yang sama (halaman login ikut terjangkau).
    print("FixPoint berjalan:")
    print(f"  Di laptop ini : http://127.0.0.1:{Config.PORT}")
    if Config.HOST == "0.0.0.0":
        for ip in _alamat_wifi():
            print(f"  Dari HP (WiFi yang sama): http://{ip}:{Config.PORT}")
    app.run(
        host=Config.HOST,
        port=Config.PORT,
        debug=False
    )
