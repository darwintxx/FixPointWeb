"""Kasir penjualan aksesoris/sparepart langsung (Fase 1 Batch B).

Terpisah dari transaksi servis: pembeli umum boleh tanpa nama,
stok berkurang dan tercatat di riwayat stok dengan pola yang sama,
nama serta harga jual/beli per item di-snapshot supaya riwayat dan
laporan tidak berubah saat sparepart diedit. Hak akses admin+kasir
dijaga app.py lewat area "kasir"; teknisi tidak bisa membuka.
"""
from decimal import Decimal, InvalidOperation

from flask import (Blueprint, abort, flash, redirect, render_template,
                   request, session, url_for)

from connection import get_connection
from models.fitur import METODE_BAYAR, catat_riwayat_stok

kasir_bp = Blueprint("kasir", __name__)


def _daftar_barang(cursor):
    cursor.execute("""
        SELECT id_sparepart, nama_sparepart, kategori, stok,
               harga_jual, satuan
        FROM sparepart
        ORDER BY nama_sparepart ASC
    """)
    return cursor.fetchall()


def _riwayat_penjualan(cursor, batas=30):
    cursor.execute("""
        SELECT p.*,
               COALESCE((SELECT SUM(dp.jumlah) FROM detail_penjualan dp
                         WHERE dp.id_penjualan = p.id_penjualan), 0)
                   AS total_item
        FROM penjualan p
        ORDER BY p.id_penjualan DESC
        LIMIT %s
    """, (batas,))
    return cursor.fetchall()


@kasir_bp.route("/kasir")
def index():
    conn = get_connection()
    if conn is None:
        return "Koneksi database gagal!", 500
    cursor = None
    try:
        cursor = conn.cursor(dictionary=True)
        return render_template(
            "kasir/index.html",
            barang=_daftar_barang(cursor),
            riwayat=_riwayat_penjualan(cursor),
            metode_bayar=METODE_BAYAR,
        )
    except Exception as error:
        print(f"Gagal membuka kasir: {error}")
        return "Terjadi kesalahan saat membuka kasir. " \
               "Periksa koneksi database.", 500
    finally:
        if cursor is not None:
            cursor.close()
        conn.close()


@kasir_bp.route("/kasir/checkout", methods=["POST"])
def checkout():
    nama_pembeli = request.form.get("nama_pembeli", "").strip()[:100] or None
    metode = request.form.get("metode", "Tunai").strip()
    if metode not in METODE_BAYAR:
        flash("Metode pembayaran tidak valid.", "danger")
        return redirect(url_for("kasir.index"))

    # Keranjang dari form: baris id_sparepart[] + jumlah[] berpasangan.
    # Item yang sama digabung dulu supaya validasi stoknya total.
    keranjang = {}
    for id_mentah, jumlah_mentah in zip(
            request.form.getlist("id_sparepart"),
            request.form.getlist("jumlah")):
        try:
            id_sparepart = int(id_mentah)
            jumlah = int(jumlah_mentah)
        except (TypeError, ValueError):
            continue
        if jumlah > 0:
            keranjang[id_sparepart] = keranjang.get(id_sparepart, 0) + jumlah
    if not keranjang:
        flash("Keranjang masih kosong. Tambahkan barang terlebih dahulu.",
              "danger")
        return redirect(url_for("kasir.index"))

    try:
        bayar = Decimal(request.form.get("bayar", "").strip() or "0")
    except InvalidOperation:
        bayar = Decimal("-1")
    if not bayar.is_finite() or bayar < 0:
        flash("Jumlah bayar tidak valid.", "danger")
        return redirect(url_for("kasir.index"))

    conn = get_connection()
    if conn is None:
        return "Koneksi database gagal!", 500
    cursor = None
    try:
        cursor = conn.cursor(dictionary=True)
        conn.start_transaction()

        # Kunci baris barang berurutan id supaya stok tidak terjual
        # melebihi jumlahnya dan tidak saling mengunci antar kasir.
        item = []
        total = Decimal("0")
        for id_sparepart in sorted(keranjang):
            jumlah = keranjang[id_sparepart]
            cursor.execute("""
                SELECT id_sparepart, nama_sparepart, stok, harga_beli,
                       harga_jual, satuan
                FROM sparepart WHERE id_sparepart = %s FOR UPDATE
            """, (id_sparepart,))
            barang = cursor.fetchone()
            if barang is None:
                conn.rollback()
                flash("Ada barang di keranjang yang tidak ditemukan. "
                      "Muat ulang halaman kasir.", "danger")
                return redirect(url_for("kasir.index"))
            if barang["stok"] < jumlah:
                conn.rollback()
                flash(
                    f"Stok {barang['nama_sparepart']} tidak cukup. "
                    f"Stok tersedia: {barang['stok']}, "
                    f"di keranjang: {jumlah}.", "danger")
                return redirect(url_for("kasir.index"))
            harga_jual = Decimal(str(barang["harga_jual"] or 0))
            harga_beli = Decimal(str(barang.get("harga_beli") or 0))
            subtotal = harga_jual * jumlah
            total += subtotal
            item.append((barang, jumlah, harga_jual, harga_beli, subtotal))

        if bayar < total:
            conn.rollback()
            flash(
                "Uang bayar kurang dari total belanja "
                f"({total:,.0f}).".replace(",", "."), "danger")
            return redirect(url_for("kasir.index"))
        kembalian = bayar - total

        cursor.execute("""
            INSERT INTO penjualan
                (nama_pembeli, total, bayar, kembalian, metode, dibuat_oleh)
            VALUES (%s, %s, %s, %s, %s, %s)
        """, (nama_pembeli, total, bayar, kembalian, metode,
              session.get("pengguna")))
        id_penjualan = cursor.lastrowid

        for barang, jumlah, harga_jual, harga_beli, subtotal in item:
            cursor.execute("""
                INSERT INTO detail_penjualan
                    (id_penjualan, id_sparepart, nama_sparepart, satuan,
                     jumlah, harga_jual_satuan, harga_beli_satuan, subtotal)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """, (id_penjualan, barang["id_sparepart"],
                  barang["nama_sparepart"], barang.get("satuan"), jumlah,
                  harga_jual, harga_beli, subtotal))
            cursor.execute("""
                UPDATE sparepart SET stok = stok - %s
                WHERE id_sparepart = %s
            """, (jumlah, barang["id_sparepart"]))
            catat_riwayat_stok(
                cursor, barang["id_sparepart"], -jumlah,
                barang["stok"] - jumlah,
                f"Terjual di kasir, penjualan #{id_penjualan}",
                session.get("pengguna"))

        conn.commit()
        flash(
            f"Penjualan #{id_penjualan} tercatat. "
            f"Kembalian: Rp {kembalian:,.0f}.".replace(",", "."),
            "success")
        return redirect(url_for("kasir.nota", id=id_penjualan))
    except Exception as error:
        conn.rollback()
        print(f"Gagal mencatat penjualan: {error}")
        flash("Penjualan gagal dicatat. Periksa kembali keranjang dan "
              "koneksi database.", "danger")
        return redirect(url_for("kasir.index"))
    finally:
        if cursor is not None:
            cursor.close()
        conn.close()


def _ambil_penjualan(id_penjualan):
    conn = get_connection()
    if conn is None:
        raise ConnectionError("Koneksi database gagal!")
    cursor = None
    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            "SELECT * FROM penjualan WHERE id_penjualan = %s",
            (id_penjualan,))
        penjualan = cursor.fetchone()
        if penjualan is None:
            return None, []
        cursor.execute("""
            SELECT * FROM detail_penjualan
            WHERE id_penjualan = %s
            ORDER BY id_detail_penjualan ASC
        """, (id_penjualan,))
        return penjualan, cursor.fetchall()
    finally:
        if cursor is not None:
            cursor.close()
        conn.close()


@kasir_bp.route("/kasir/<int:id>/nota")
def nota(id):
    try:
        penjualan, item = _ambil_penjualan(id)
    except Exception as error:
        print(f"Gagal membuka nota penjualan: {error}")
        return "Nota penjualan tidak bisa dibuka. " \
               "Periksa koneksi database.", 500
    if penjualan is None:
        flash("Penjualan tidak ditemukan!", "warning")
        return redirect(url_for("kasir.index"))
    return render_template("kasir/nota.html", penjualan=penjualan, item=item)


@kasir_bp.route("/kasir/<int:id>/struk/<int:lebar>")
def struk(id, lebar):
    if lebar not in (58, 80):
        abort(404)
    try:
        penjualan, item = _ambil_penjualan(id)
    except Exception as error:
        print(f"Gagal membuka struk penjualan: {error}")
        return "Struk penjualan tidak bisa dibuka. " \
               "Periksa koneksi database.", 500
    if penjualan is None:
        flash("Penjualan tidak ditemukan!", "warning")
        return redirect(url_for("kasir.index"))
    return render_template("kasir/struk.html", penjualan=penjualan,
                           item=item, lebar=lebar)
