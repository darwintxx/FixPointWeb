"""Persetujuan estimasi servis lewat link publik (Fase 1 Batch B).

Keamanan: token acak 32 byte dari secrets, yang disimpan di database
hanya hash SHA-256-nya, link kedaluwarsa 7 hari, dan sekali dijawab
tidak bisa diubah lagi lewat link yang sama. Halaman publik hanya
menampilkan nama toko, nomor nota, perangkat, keluhan ringkas, dan
rincian estimasi snapshot: tanpa nomor telepon, IMEI penuh, pola
kunci, atau tanda tangan.

Snapshot: nominal dan rincian dikunci saat link dibuat. Bila biaya
di aplikasi berubah sesudahnya, pelanggan tetap melihat dan
menyetujui angka snapshot itu; detail transaksi menandai bila
estimasi sekarang sudah berbeda dari snapshot, dan admin bisa
membuat link baru (link lama yang belum dijawab langsung gugur).
"""
import json
import secrets
from datetime import datetime, timedelta
from decimal import Decimal

from flask import (Blueprint, flash, redirect, render_template, request,
                   session, url_for)

from connection import get_connection
from models.fitur import hash_token_persetujuan, samarkan

persetujuan_bp = Blueprint("persetujuan", __name__)

UMUR_LINK_HARI = 7
STATUS_FINAL = ("Diambil", "Dibatalkan")


def _parse_waktu(nilai):
    if nilai is None:
        return None
    if isinstance(nilai, datetime):
        return nilai
    try:
        return datetime.fromisoformat(str(nilai)[:19])
    except ValueError:
        return None


def _kedaluwarsa(baris):
    batas = _parse_waktu(baris.get("kedaluwarsa_pada"))
    return batas is not None and datetime.now() > batas


def persetujuan_terbaru(cursor, id_servis):
    cursor.execute("""
        SELECT * FROM persetujuan_estimasi
        WHERE id_servis = %s
        ORDER BY id_persetujuan DESC LIMIT 1
    """, (id_servis,))
    return cursor.fetchone()


@persetujuan_bp.route(
    "/transaksi/detail/<int:id>/persetujuan", methods=["POST"])
def buat(id):
    """Admin/kasir membuat link persetujuan baru dari detail transaksi.

    Token mentah hanya muncul sekali di sesi admin ini (untuk tombol
    WhatsApp dan salin link); database hanya menyimpan hash-nya.
    """
    conn = get_connection()
    if conn is None:
        return "Koneksi database gagal!", 500
    cursor = None
    try:
        cursor = conn.cursor(dictionary=True)
        conn.start_transaction()
        cursor.execute("""
            SELECT ts.*, p.merek, p.model, pl.nama AS nama_pelanggan,
                   pl.no_telepon
            FROM transaksi_servis ts
            JOIN perangkat p ON ts.id_perangkat = p.id_perangkat
            JOIN pelanggan pl ON p.id_pelanggan = pl.id_pelanggan
            WHERE ts.id_servis = %s FOR UPDATE
        """, (id,))
        transaksi = cursor.fetchone()
        if transaksi is None:
            conn.rollback()
            flash("Transaksi servis tidak ditemukan!", "warning")
            return redirect(url_for("transaksi.index"))
        if transaksi["status_servis"] in STATUS_FINAL:
            conn.rollback()
            flash(
                f"Transaksi sudah berstatus {transaksi['status_servis']}, "
                "link persetujuan tidak perlu dibuat lagi.", "warning")
            return redirect(url_for("transaksi.detail", id=id))

        terakhir = persetujuan_terbaru(cursor, id)
        if terakhir and terakhir["status"] == "disetujui":
            conn.rollback()
            flash("Estimasi sudah disetujui pelanggan, link baru "
                  "tidak diperlukan.", "warning")
            return redirect(url_for("transaksi.detail", id=id))

        cursor.execute("""
            SELECT ds.jumlah, ds.harga_satuan, ds.subtotal,
                   s.nama_sparepart, s.satuan
            FROM detail_sparepart ds
            JOIN sparepart s ON ds.id_sparepart = s.id_sparepart
            WHERE ds.id_servis = %s
            ORDER BY ds.id_detail ASC
        """, (id,))
        rincian = [{
            "nama": b["nama_sparepart"],
            "jumlah": int(b["jumlah"]),
            "satuan": b.get("satuan") or "",
            "harga_satuan": float(b["harga_satuan"] or 0),
            "subtotal": float(b["subtotal"] or 0),
        } for b in cursor.fetchall()]
        jasa = Decimal(str(transaksi.get("biaya_jasa") or 0))
        total_sparepart = sum(
            (Decimal(str(b["subtotal"])) for b in rincian), Decimal("0"))
        total = jasa + total_sparepart

        # Link lama yang belum dijawab gugur begitu link baru dibuat.
        cursor.execute("""
            UPDATE persetujuan_estimasi SET token_aktif = 0
            WHERE id_servis = %s AND status = 'menunggu'
        """, (id,))

        token = secrets.token_urlsafe(32)
        kedaluwarsa = datetime.now() + timedelta(days=UMUR_LINK_HARI)
        cursor.execute("""
            INSERT INTO persetujuan_estimasi
                (id_servis, token_hash, token_aktif, status,
                 estimasi_jasa, estimasi_sparepart, estimasi_total,
                 rincian_snapshot, dibuat_oleh, kedaluwarsa_pada)
            VALUES (%s, %s, 1, 'menunggu', %s, %s, %s, %s, %s, %s)
        """, (id, hash_token_persetujuan(token), jasa, total_sparepart,
              total, json.dumps(rincian, ensure_ascii=False),
              session.get("pengguna"),
              kedaluwarsa.strftime("%Y-%m-%d %H:%M:%S")))
        conn.commit()

        url = url_for("persetujuan.publik", token=token, _external=True)
        # Token mentah hanya hidup di sesi ini, tidak di database.
        session[f"link_persetujuan_{id}"] = url
        flash("Link persetujuan dibuat dan berlaku 7 hari. Kirim ke "
              "pelanggan lewat tombol WhatsApp di bawah ini.", "success")
        return redirect(url_for("transaksi.detail", id=id))
    except Exception as error:
        conn.rollback()
        print(f"Gagal membuat link persetujuan: {error}")
        flash("Link persetujuan gagal dibuat. Periksa koneksi database.",
              "danger")
        return redirect(url_for("transaksi.detail", id=id))
    finally:
        if cursor is not None:
            cursor.close()
        conn.close()


def _ambil_dari_token(token):
    """Baris persetujuan + data publik terbatas, atau (None, None)."""
    if not token or len(token) > 128:
        return None, None, None
    conn = get_connection()
    if conn is None:
        raise ConnectionError("Koneksi database gagal!")
    cursor = None
    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute("""
            SELECT pe.*, ts.keluhan, ts.status_servis,
                   p.jenis_perangkat, p.merek, p.model, p.imei,
                   p.nomor_seri
            FROM persetujuan_estimasi pe
            JOIN transaksi_servis ts ON ts.id_servis = pe.id_servis
            JOIN perangkat p ON p.id_perangkat = ts.id_perangkat
            WHERE pe.token_hash = %s AND pe.token_aktif = 1
        """, (hash_token_persetujuan(token),))
        baris = cursor.fetchone()
        return baris, cursor, conn
    except Exception:
        if cursor is not None:
            cursor.close()
        conn.close()
        raise


def _konteks_publik(baris):
    try:
        rincian = json.loads(baris.get("rincian_snapshot") or "[]")
    except (ValueError, TypeError):
        rincian = []
    keluhan = (baris.get("keluhan") or "").strip()
    if len(keluhan) > 160:
        keluhan = keluhan[:157].rstrip() + "..."
    return {
        "persetujuan": baris,
        "rincian": rincian,
        "keluhan_ringkas": keluhan,
        "imei_samar": samarkan(baris.get("imei") or baris.get("nomor_seri")),
    }


@persetujuan_bp.route("/persetujuan/<token>", methods=["GET", "POST"])
def publik(token):
    """Halaman publik persetujuan: tanpa login, hanya pemegang link."""
    try:
        baris, cursor, conn = _ambil_dari_token(token)
    except Exception as error:
        print(f"Gagal membuka persetujuan: {error}")
        return render_template(
            "persetujuan/publik.html", keadaan="galat"), 500
    if baris is None:
        if cursor is not None:
            cursor.close()
        if conn is not None:
            conn.close()
        # Token salah atau link lama yang sudah diganti: pesan yang
        # sama, tanpa membocorkan data apa pun.
        return render_template(
            "persetujuan/publik.html", keadaan="tidak_valid"), 404
    try:
        if baris["status"] == "menunggu" and _kedaluwarsa(baris):
            return render_template(
                "persetujuan/publik.html", keadaan="kedaluwarsa"), 410

        if request.method == "POST":
            if baris["status"] != "menunggu":
                # Sekali dijawab tidak bisa diubah lewat link yang sama.
                return render_template(
                    "persetujuan/publik.html", keadaan="sudah_dijawab",
                    **_konteks_publik(baris))
            jawaban = request.form.get("jawaban", "").strip()
            if jawaban not in ("disetujui", "ditolak"):
                flash("Pilih Setuju atau Tolak terlebih dahulu.", "danger")
                return render_template(
                    "persetujuan/publik.html", keadaan="menunggu",
                    **_konteks_publik(baris))
            if not request.form.get("konfirmasi"):
                flash("Centang konfirmasi dulu sebelum mengirim jawaban.",
                      "danger")
                return render_template(
                    "persetujuan/publik.html", keadaan="menunggu",
                    **_konteks_publik(baris))
            catatan = request.form.get(
                "catatan_pelanggan", "").strip()[:255] or None
            # Syarat status='menunggu' membuat jawaban kedua (klik
            # ganda / dua tab) tidak menimpa jawaban pertama.
            cursor.execute("""
                UPDATE persetujuan_estimasi
                SET status = %s, catatan_pelanggan = %s,
                    dijawab_pada = %s
                WHERE id_persetujuan = %s AND status = 'menunggu'
                  AND token_aktif = 1
            """, (jawaban, catatan,
                  datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                  baris["id_persetujuan"]))
            berubah = cursor.rowcount
            conn.commit()
            baris = dict(baris)
            if berubah:
                baris["status"] = jawaban
                baris["catatan_pelanggan"] = catatan
            return render_template(
                "persetujuan/publik.html",
                keadaan="sudah_dijawab" if not berubah else "terkirim",
                **_konteks_publik(baris))

        keadaan = "menunggu" if baris["status"] == "menunggu" \
            else "sudah_dijawab"
        return render_template(
            "persetujuan/publik.html", keadaan=keadaan,
            **_konteks_publik(baris))
    finally:
        cursor.close()
        conn.close()
