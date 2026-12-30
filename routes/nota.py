import re
from decimal import Decimal

from flask import (Blueprint, abort, flash, redirect, render_template,
                   request, url_for)

from connection import get_connection
from models.fitur import (info_garansi, ringkasan_bayar, samarkan,
                          total_dibayar)
from keamanan import (catat_percobaan_gagal, percobaan_terkunci,
                      token_cek_nota_valid)
from models.kode_qr import qr_cek_nota

nota_bp = Blueprint("nota", __name__)


def _hanya_angka(teks):
    return re.sub(r"\D", "", teks or "")


def _samarkan_nama(nama):
    """Nama pelanggan di halaman publik: nama depan + inisial saja."""
    bagian = (nama or "").split()
    if not bagian:
        return "-"
    if len(bagian) == 1:
        return bagian[0]
    return bagian[0] + " " + "".join(
        kata[0].upper() + "." for kata in bagian[1:] if kata)


def _ambil_nota(id_servis):
    conn = get_connection()
    if conn is None:
        raise ConnectionError("Koneksi database gagal!")
    cursor = None
    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute("""
            SELECT ts.*, p.jenis_perangkat, p.merek, p.model, p.nomor_seri, p.imei,
                   pl.nama AS nama_pelanggan, pl.no_telepon,
                   t.nama_teknisi
            FROM transaksi_servis ts
            JOIN perangkat p ON ts.id_perangkat = p.id_perangkat
            JOIN pelanggan pl ON p.id_pelanggan = pl.id_pelanggan
            JOIN teknisi t ON ts.id_teknisi = t.id_teknisi
            WHERE ts.id_servis = %s
        """, (id_servis,))
        transaksi = cursor.fetchone()
        if transaksi is not None:
            # Pola kunci tidak pernah ikut ke nota/struk/publik.
            transaksi.pop("pola_kunci", None)
        if transaksi is None:
            return None, [], Decimal("0.00"), Decimal("0.00"), None, None

        cursor.execute("""
            SELECT ds.jumlah, ds.harga_satuan, ds.subtotal,
                   s.nama_sparepart, s.satuan
            FROM detail_sparepart ds
            JOIN sparepart s ON ds.id_sparepart = s.id_sparepart
            WHERE ds.id_servis = %s
            ORDER BY ds.id_detail ASC
        """, (id_servis,))
        sparepart = cursor.fetchall()
        total_sparepart = sum(
            (item["subtotal"] or Decimal("0.00") for item in sparepart),
            Decimal("0.00"),
        )
        total_biaya = (transaksi.get("biaya_jasa") or Decimal("0.00")) \
            + total_sparepart
        bayar = ringkasan_bayar(
            total_biaya, total_dibayar(cursor, id_servis))
        return (transaksi, sparepart, total_sparepart, total_biaya,
                bayar, info_garansi(transaksi))
    finally:
        if cursor is not None:
            cursor.close()
        conn.close()


@nota_bp.route("/cek-nota", methods=["GET", "POST"])
def cek():
    """Cek status servis untuk pelanggan, tanpa login.

    Dua jalan masuk: tautan bertoken dari QR/WhatsApp (token HMAC
    yang tidak bisa ditebak dari nomor nota), atau manual dengan
    nomor nota + nomor telepon terdaftar yang kena rate limit per
    IP dan per nomor nota. Nama pelanggan selalu disamarkan.
    """
    transaksi = None
    sparepart = []
    total_sparepart = total_biaya = Decimal("0.00")
    bayar = garansi = None
    kode_nota = _hanya_angka(
        request.args.get("nota", "") or request.args.get("kode_nota", "")
    )[:20]
    nota_terisi_awal = bool(kode_nota)
    no_telepon = ""

    # Tautan bertoken: pemegang QR/tautan WhatsApp langsung melihat
    # statusnya. Token salah diam-diam jatuh ke form manual, tanpa
    # membocorkan apakah nomor notanya ada.
    if request.method == "GET" and kode_nota and token_cek_nota_valid(
            int(kode_nota), request.args.get("token", "")):
        try:
            hasil = _ambil_nota(int(kode_nota))
        except Exception as error:
            print(f"Gagal mengecek nota: {error}")
            hasil = (None, [], Decimal("0.00"), Decimal("0.00"), None, None)
        if hasil[0]:
            (transaksi, sparepart, total_sparepart, total_biaya,
             bayar, garansi) = hasil

    if request.method == "POST":
        kode_nota = request.form.get("kode_nota", "").strip()
        no_telepon = request.form.get("no_telepon", "").strip()
        # Terima format "3", "#3", maupun "NOTA #3".
        angka = _hanya_angka(kode_nota)
        id_servis = int(angka) if angka else None

        if not id_servis or not _hanya_angka(no_telepon):
            flash("Isi nomor nota dan nomor telepon yang terdaftar.", "danger")
        elif percobaan_terkunci("cek_nota", request.remote_addr,
                                str(id_servis)) or \
                percobaan_terkunci("cek_nota_ip", request.remote_addr,
                                   "") or \
                percobaan_terkunci("cek_nota_global", "",
                                   str(id_servis)):
            # Kunci sementara setelah gagal berulang, supaya nomor
            # telepon pelanggan tidak bisa ditebak brute force.
            flash("Terlalu banyak percobaan gagal. "
                  "Coba lagi dalam 15 menit.", "danger")
            return render_template(
                "nota/cek.html", transaksi=None, sparepart_digunakan=[],
                total_sparepart=Decimal("0.00"),
                total_biaya=Decimal("0.00"), bayar=None, garansi=None,
                kode_nota=kode_nota, imei_samar="",
                nota_terisi_awal=nota_terisi_awal,
                no_telepon=no_telepon), 429
        else:
            try:
                hasil = _ambil_nota(id_servis)
            except Exception as error:
                print(f"Gagal mengecek nota: {error}")
                flash("Pengecekan gagal. Coba lagi sebentar lagi.", "danger")
                hasil = (None, [], Decimal("0.00"), Decimal("0.00"), None, None)

            kandidat = hasil[0]
            if kandidat and _hanya_angka(kandidat["no_telepon"]) == \
                    _hanya_angka(no_telepon):
                (transaksi, sparepart, total_sparepart, total_biaya,
                 bayar, garansi) = hasil
            else:
                catat_percobaan_gagal("cek_nota", request.remote_addr,
                                      str(id_servis))
                catat_percobaan_gagal("cek_nota_ip", request.remote_addr,
                                      "")
                catat_percobaan_gagal("cek_nota_global", "",
                                      str(id_servis))
                # Pesan yang sama untuk nota tidak ada / telepon salah.
                flash("Nota tidak ditemukan. Periksa nomor nota dan nomor "
                      "telepon yang terdaftar.", "danger")

    if transaksi:
        # Halaman publik tidak menampilkan nama lengkap pelanggan.
        transaksi = dict(transaksi)
        transaksi["nama_pelanggan"] = _samarkan_nama(
            transaksi.get("nama_pelanggan"))
        transaksi.pop("no_telepon", None)
        transaksi.pop("tanda_tangan", None)

    return render_template(
        "nota/cek.html",
        transaksi=transaksi,
        sparepart_digunakan=sparepart,
        total_sparepart=total_sparepart,
        total_biaya=total_biaya,
        bayar=bayar,
        garansi=garansi,
        kode_nota=kode_nota,
        imei_samar=samarkan(
            transaksi.get("imei") or transaksi.get("nomor_seri"))
        if transaksi else "",
        nota_terisi_awal=nota_terisi_awal,
        no_telepon=no_telepon,
    )


def _konteks_cetak(id):
    """Data bersama nota cetak dan struk thermal, termasuk QR cek status.

    Mengembalikan (konteks, None) atau (None, respons_error).
    """
    try:
        (transaksi, sparepart, total_sparepart, total_biaya,
         bayar, garansi) = _ambil_nota(id)
    except Exception as error:
        print(f"Gagal membuka nota: {error}")
        return None, ("Nota tidak bisa dibuka. Periksa koneksi database.",
                      500)

    if transaksi is None:
        flash("Transaksi servis tidak ditemukan!", "warning")
        return None, redirect(url_for("transaksi.index"))

    url_qr, qr_data_uri = qr_cek_nota(transaksi["id_servis"])
    return {
        "transaksi": transaksi,
        "sparepart_digunakan": sparepart,
        "total_sparepart": total_sparepart,
        "total_biaya": total_biaya,
        "bayar": bayar,
        "garansi": garansi,
        "url_cek_nota": url_qr,
        "qr_cek_nota": qr_data_uri,
    }, None


@nota_bp.route("/transaksi/detail/<int:id>/nota")
def cetak(id):
    """Nota siap cetak untuk admin yang sudah login."""
    konteks, error = _konteks_cetak(id)
    if error is not None:
        return error
    return render_template("nota/cetak.html", **konteks)


@nota_bp.route("/transaksi/detail/<int:id>/struk/<int:lebar>")
def struk(id, lebar):
    """Struk thermal 58 mm atau 80 mm, siap cetak dari browser."""
    if lebar not in (58, 80):
        abort(404)
    konteks, error = _konteks_cetak(id)
    if error is not None:
        return error
    return render_template("nota/struk.html", lebar=lebar, **konteks)
