import logging
import math
import re
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from flask import (Blueprint, Response, flash, redirect, render_template,
                   request, session, url_for)

from connection import get_connection
from models.fitur import PERAN, peran_aman
from keamanan import (bersihkan_percobaan, catat_percobaan_gagal,
                             percobaan_terkunci)
from models.pengguna import Pengguna

auth_bp = Blueprint("auth", __name__)
logger = logging.getLogger("fixpoint.auth")

PANJANG_PASSWORD_MINIMAL = 12
pengguna_model = Pengguna()


def _tujuan_aman(tujuan):
    """Hanya izinkan redirect ke path lokal setelah login.

    Backslash ditolak: browser menormalisasi "/\\evil.com" menjadi
    "//evil.com" (domain luar). Karakter kontrol juga ditolak, dan
    hasil parse tidak boleh punya scheme/netloc.
    """
    from urllib.parse import urlparse

    if not tujuan or not tujuan.startswith("/") \
            or tujuan.startswith("//") \
            or "\\" in tujuan \
            or any(ord(c) < 32 for c in tujuan):
        return url_for("dashboard")
    hasil = urlparse(tujuan)
    if hasil.scheme or hasil.netloc:
        return url_for("dashboard")
    return tujuan


@auth_bp.route("/setup-admin", methods=["GET", "POST"])
def setup():
    """Buat akun admin pertama. Tertutup setelah ada pengguna."""
    try:
        if pengguna_model.ada_pengguna():
            return redirect(url_for("auth.login"))
    except Exception as error:
        print(f"Gagal memeriksa pengguna: {error}")
        return "Gagal membuka halaman setup. Periksa koneksi database.", 500

    if request.method == "POST":
        if percobaan_terkunci("setup", request.remote_addr, ""):
            flash("Terlalu banyak percobaan gagal. "
                  "Coba lagi dalam 15 menit.", "danger")
            return render_template("auth/setup.html"), 429
        username = request.form.get("username", "").strip().lower()
        nama = request.form.get("nama", "").strip()
        password = request.form.get("password", "")
        konfirmasi = request.form.get("konfirmasi_password", "")

        if not re.fullmatch(r"[a-z0-9_.-]{3,50}", username):
            catat_percobaan_gagal("setup", request.remote_addr, "")
            flash("Username 3-50 karakter: huruf kecil, angka, titik, "
                  "strip, atau garis bawah.", "danger")
        elif len(password) < PANJANG_PASSWORD_MINIMAL:
            catat_percobaan_gagal("setup", request.remote_addr, "")
            flash("Password minimal 12 karakter.", "danger")
        elif password != konfirmasi:
            catat_percobaan_gagal("setup", request.remote_addr, "")
            flash("Konfirmasi password tidak sama.", "danger")
        else:
            try:
                # Atomik: request setup bersamaan tidak bisa sama-sama
                # membuat admin pertama.
                dibuat = pengguna_model.buat_admin_pertama(
                    username, nama or username, password)
            except Exception as error:
                print(f"Gagal membuat admin: {error}")
                flash("Akun admin gagal dibuat. Periksa koneksi database.",
                      "danger")
                return redirect(url_for("auth.setup"))
            if not dibuat:
                flash("Akun admin sudah ada. Silakan login.", "warning")
                return redirect(url_for("auth.login"))
            session.clear()
            session.permanent = True
            session["pengguna"] = username
            session["nama_pengguna"] = nama or username
            session["peran"] = "admin"
            session["sesi_versi"] = 1
            flash("Akun admin berhasil dibuat. Selamat datang di FixPoint!",
                  "success")
            return redirect(url_for("dashboard"))

    return render_template("auth/setup.html")


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if session.get("pengguna"):
        return redirect(url_for("dashboard"))

    try:
        if not pengguna_model.ada_pengguna():
            return redirect(url_for("auth.setup"))
    except Exception as error:
        print(f"Gagal memeriksa pengguna: {error}")
        return "Gagal membuka halaman login. Periksa koneksi database.", 500

    if request.method == "POST":
        username = request.form.get("username", "").strip().lower()
        password = request.form.get("password", "")
        ip = request.remote_addr
        # Kunci sementara: 5 gagal/15 menit per IP+username, atau
        # 20 gagal/15 menit per IP. Pesan tidak membedakan username
        # ada atau tidak, dan password tidak diperiksa saat terkunci.
        if percobaan_terkunci("login", ip, username) or \
                percobaan_terkunci("login_ip", ip, ""):
            logger.warning(
                "Login ditolak rate limit: username=%s ip=%s",
                username, ip)
            flash("Terlalu banyak percobaan gagal. "
                  "Coba lagi dalam 15 menit.", "danger")
            return render_template("auth/login.html"), 429
        try:
            pengguna = pengguna_model.verifikasi(username, password)
        except Exception as error:
            print(f"Gagal memverifikasi login: {error}")
            pengguna = None

        if pengguna is None:
            catat_percobaan_gagal("login", ip, username)
            catat_percobaan_gagal("login_ip", ip, "")
            logger.warning(
                "Login gagal: username=%s ip=%s", username, ip)
            flash("Username atau password salah.", "danger")
        else:
            bersihkan_percobaan("login", ip, username)
            tujuan = _tujuan_aman(request.args.get("next", ""))
            session.clear()
            session.permanent = True
            session["pengguna"] = pengguna["username"]
            session["nama_pengguna"] = pengguna.get("nama") or pengguna["username"]
            session["peran"] = peran_aman(pengguna.get("peran"))
            session["sesi_versi"] = pengguna.get("sesi_versi") or 1
            flash(f"Selamat datang, {session['nama_pengguna']}!", "success")
            return redirect(tujuan)

    return render_template("auth/login.html")


@auth_bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("Kamu sudah keluar. Sampai jumpa!", "success")
    return redirect(url_for("auth.login"))


@auth_bp.route("/pengguna", methods=["GET", "POST"])
def pengguna():
    """Kelola akun login. Hanya bisa dibuka setelah login (dijaga app.py)."""
    if request.method == "POST":
        if percobaan_terkunci("setup", request.remote_addr, ""):
            flash("Terlalu banyak percobaan gagal. "
                  "Coba lagi dalam 15 menit.", "danger")
            return render_template("auth/setup.html"), 429
        username = request.form.get("username", "").strip().lower()
        nama = request.form.get("nama", "").strip()
        password = request.form.get("password", "")
        konfirmasi = request.form.get("konfirmasi_password", "")
        peran = request.form.get("peran", "admin").strip().lower()

        if not re.fullmatch(r"[a-z0-9_.-]{3,50}", username):
            flash("Username 3-50 karakter: huruf kecil, angka, titik, "
                  "strip, atau garis bawah.", "danger")
        elif len(password) < PANJANG_PASSWORD_MINIMAL:
            flash("Password minimal 12 karakter.", "danger")
        elif password != konfirmasi:
            flash("Konfirmasi password tidak sama.", "danger")
        elif peran not in PERAN:
            flash("Peran tidak valid. Pilih admin, teknisi, atau kasir.",
                  "danger")
        elif pengguna_model.cari_username(username):
            flash("Username sudah dipakai akun lain.", "warning")
        else:
            try:
                pengguna_model.buat_admin(username, nama or username, password, peran)
                flash(f"Akun {username} berhasil dibuat.", "success")
            except Exception as error:
                print(f"Gagal membuat akun: {error}")
                flash("Akun gagal dibuat. Periksa koneksi database.", "danger")
        return redirect(url_for("auth.pengguna"))

    return render_template(
        "auth/pengguna.html",
        daftar_pengguna=pengguna_model.semua(),
        pengguna_aktif=session.get("pengguna"),
    )


@auth_bp.route("/pengguna/<username>")
def detail_pengguna(username):
    """Detail satu akun: ubah peran, reset password, hapus akun."""
    akun = pengguna_model.cari_username(username)
    if akun is None:
        flash("Akun tidak ditemukan.", "warning")
        return redirect(url_for("auth.pengguna"))
    return render_template(
        "auth/detail_pengguna.html",
        akun=akun,
        pengguna_aktif=session.get("pengguna"),
    )


@auth_bp.route("/pengguna/<username>/reset-password", methods=["POST"])
def reset_password(username):
    password = request.form.get("password", "")
    if len(password) < PANJANG_PASSWORD_MINIMAL:
        flash("Password baru minimal 12 karakter.", "danger")
    elif not pengguna_model.cari_username(username):
        flash("Akun tidak ditemukan.", "warning")
    else:
        pengguna_model.reset_password(username, password)
        flash(f"Password akun {username} berhasil direset.", "success")
    return redirect(url_for("auth.detail_pengguna", username=username))


@auth_bp.route("/pengguna/<username>/hapus", methods=["POST"])
def hapus_pengguna(username):
    if username == session.get("pengguna"):
        flash("Akun yang sedang kamu pakai tidak bisa dihapus.", "warning")
    elif pengguna_model.jumlah() <= 1:
        flash("Akun terakhir tidak bisa dihapus.", "warning")
    elif (pengguna_model.cari_username(username) or {}).get("peran") == "admin" \
            and pengguna_model.jumlah_admin() <= 1:
        flash("Admin terakhir tidak bisa dihapus.", "warning")
    elif not pengguna_model.cari_username(username):
        flash("Akun tidak ditemukan.", "warning")
    else:
        pengguna_model.hapus(username)
        flash(f"Akun {username} berhasil dihapus.", "success")
    return redirect(url_for("auth.pengguna"))


@auth_bp.route("/pengguna/<username>/peran", methods=["POST"])
def ubah_peran(username):
    """Ganti peran akun lain. Peran sendiri & admin terakhir dilindungi."""
    peran = request.form.get("peran", "").strip().lower()
    akun = pengguna_model.cari_username(username)
    if peran not in PERAN:
        flash("Peran tidak valid. Pilih admin, teknisi, atau kasir.",
              "danger")
    elif akun is None:
        flash("Akun tidak ditemukan.", "warning")
    elif username == session.get("pengguna"):
        flash("Peran akun yang sedang kamu pakai tidak bisa diubah sendiri.",
              "warning")
    elif peran_aman(akun.get("peran")) == "admin" and peran != "admin" \
            and pengguna_model.jumlah_admin() <= 1:
        flash("Admin terakhir tidak bisa diturunkan perannya.", "warning")
    else:
        pengguna_model.ubah_peran(username, peran)
        flash(f"Peran akun {username} sekarang {peran}.", "success")
    return redirect(url_for("auth.detail_pengguna", username=username))


def _nilai_sql(nilai):
    """Ubah satu nilai kolom menjadi literal SQL yang aman diimpor MySQL."""
    if nilai is None:
        return "NULL"
    if isinstance(nilai, bool):
        return "1" if nilai else "0"
    if isinstance(nilai, int):
        return str(nilai)
    if isinstance(nilai, float):
        # nan/inf tidak punya literal SQL yang valid.
        return repr(nilai) if math.isfinite(nilai) else "NULL"
    if isinstance(nilai, Decimal):
        return str(nilai) if nilai.is_finite() else "NULL"
    # datetime adalah turunan date, jadi harus diperiksa lebih dulu.
    # date murni tidak menerima argumen sep pada isoformat().
    if isinstance(nilai, datetime):
        return "'" + nilai.isoformat(sep=" ") + "'"
    if isinstance(nilai, date):
        return "'" + nilai.isoformat() + "'"
    if isinstance(nilai, time):
        return "'" + nilai.isoformat() + "'"
    if isinstance(nilai, timedelta):
        # Kolom TIME MySQL kembali sebagai timedelta; format H:MM:SS
        # (jam boleh lebih dari 24 dan boleh negatif).
        total = nilai.total_seconds()
        tanda = "-" if total < 0 else ""
        total = abs(total)
        jam = int(total // 3600)
        menit = int(total % 3600 // 60)
        detik = total % 60
        teks_detik = (f"{detik:09.6f}" if detik % 1
                      else f"{int(detik):02d}")
        return f"'{tanda}{jam}:{menit:02d}:{teks_detik}'"
    if isinstance(nilai, (bytes, bytearray, memoryview)):
        # Literal heksadesimal supaya blob/foto tidak rusak.
        return "X'" + bytes(nilai).hex() + "'"
    teks = (str(nilai)
            .replace("\\", "\\\\")
            .replace("'", "''")
            .replace("\0", "\\0")
            .replace("\n", "\\n")
            .replace("\r", "\\r")
            .replace("\t", "\\t")
            .replace("\x1a", "\\Z"))
    return "'" + teks + "'"


@auth_bp.route("/backup-database", methods=["GET", "POST"])
def backup_database():
    """Unduh backup .sql seluruh tabel (khusus admin, dijaga app.py).

    GET hanya menampilkan halaman konfirmasi. File baru dibuat
    setelah POST dengan password admin yang benar (CSRF dijaga
    app.py), supaya sesi yang tertinggal terbuka tidak cukup untuk
    mengunduh seluruh database. Dibuat murni dengan Python supaya
    tidak bergantung mysqldump.
    """
    if request.method == "GET":
        return render_template("auth/backup.html")
    ip = request.remote_addr
    username = session.get("pengguna", "")
    if percobaan_terkunci("backup", ip, username):
        flash("Terlalu banyak percobaan gagal. "
              "Coba lagi dalam 15 menit.", "danger")
        return render_template("auth/backup.html"), 429
    password = request.form.get("password", "")
    try:
        terverifikasi = pengguna_model.verifikasi(username, password)
    except Exception as error:
        print(f"Gagal memverifikasi password backup: {error}")
        terverifikasi = None
    if terverifikasi is None:
        catat_percobaan_gagal("backup", ip, username)
        logger.warning(
            "Konfirmasi password backup gagal: username=%s ip=%s",
            username, ip)
        flash("Password salah. Backup tidak dibuat.", "danger")
        return redirect(url_for("auth.backup_database"))
    bersihkan_percobaan("backup", ip, username)
    logger.warning("Backup database diunduh: username=%s ip=%s",
                   username, ip)
    conn = get_connection()
    if conn is None:
        return "Koneksi database gagal!", 500
    cursor = None
    try:
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SHOW TABLES")
            baris_tabel = cursor.fetchall()
            daftar_tabel = [list(b.values())[0] for b in baris_tabel]
            mysql = True
        except Exception:
            cursor.execute(
                "SELECT name FROM sqlite_master WHERE type='table' "
                "AND name NOT LIKE 'sqlite_%' ORDER BY name")
            daftar_tabel = [b["name"] for b in cursor.fetchall()]
            mysql = False

        # Catatan rate limit bersifat operasional, tidak ikut backup.
        daftar_tabel = [t for t in daftar_tabel
                        if t != "percobaan_akses"]
        bagian = [
            "-- Backup database FixPoint",
            f"-- Dibuat {datetime.now():%Y-%m-%d %H:%M:%S}",
            "-- PERINGATAN: file ini berisi seluruh data pelanggan,",
            "-- hash password akun login, tanda tangan pelanggan, dan",
            "-- pola kunci layar terenkripsi (berawalan v1:). Pola kunci",
            "-- hanya terbaca dengan SECRET_KEY yang sama, atau dengan",
            "-- POLA_KUNCI_ENCRYPTION_KEY yang sama bila itu yang dipakai.",
            "-- Simpan offline di tempat terenkripsi. Jangan kirim lewat",
            "-- WhatsApp atau email, dan jangan unggah ke tempat publik.",
            "",
        ]
        if mysql:
            bagian += ["SET FOREIGN_KEY_CHECKS=0;", ""]
        for tabel in daftar_tabel:
            buat = None
            if mysql:
                try:
                    cursor.execute(f"SHOW CREATE TABLE `{tabel}`")
                    hasil = cursor.fetchone()
                    buat = list(hasil.values())[1] if hasil else None
                except Exception:
                    buat = None
            else:
                cursor.execute(
                    "SELECT sql FROM sqlite_master "
                    "WHERE type='table' AND name=%s", (tabel,))
                hasil = cursor.fetchone()
                buat = hasil["sql"] if hasil else None
            bagian.append(f"-- Tabel: {tabel}")
            if buat:
                bagian.append(f"DROP TABLE IF EXISTS `{tabel}`;")
                bagian.append(buat.rstrip().rstrip(";") + ";")
            cursor.execute(f"SELECT * FROM `{tabel}`")
            baris_baris = cursor.fetchall()
            for baris in baris_baris:
                kolom = ", ".join(f"`{k}`" for k in baris.keys())
                nilai = ", ".join(_nilai_sql(v) for v in baris.values())
                bagian.append(
                    f"INSERT INTO `{tabel}` ({kolom}) VALUES ({nilai});")
            bagian.append("")
        if mysql:
            bagian.append("SET FOREIGN_KEY_CHECKS=1;")

        isi = "\n".join(bagian) + "\n"
        nama_file = datetime.now().strftime(
            "fixpoint-backup-%Y%m%d-%H%M.sql")
        return Response(
            isi,
            mimetype="application/sql",
            headers={"Content-Disposition":
                     f'attachment; filename="{nama_file}"',
                     # Berisi hash password + seluruh data pelanggan:
                     # jangan sampai tersimpan di cache browser/proxy.
                     "Cache-Control": "private, no-store"},
        )
    except Exception as error:
        print(f"Gagal membuat backup: {error}")
        return "Backup gagal dibuat. Periksa koneksi database.", 500
    finally:
        if cursor is not None:
            cursor.close()
        conn.close()
