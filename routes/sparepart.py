from decimal import Decimal, InvalidOperation

from flask import (Blueprint, flash, redirect, render_template, request,
                   session, url_for)
import mysql.connector

from models.fitur import catat_riwayat_stok_baru
from models.sparepart import Sparepart

sparepart_bp = Blueprint("sparepart", __name__)
sparepart_model = Sparepart()

KATEGORI = ("Baterai", "LCD", "Charging", "Flexible", "IC", "Kamera", "Lainnya")
SATUAN = ("Pcs", "Unit", "Set")


def _ambil_form():
    """Baca & validasi form. Mengembalikan (data, pesan_error)."""
    nama = request.form.get("nama_sparepart", "").strip()
    kategori = request.form.get("kategori", "").strip()
    satuan = request.form.get("satuan", "").strip()

    if not nama:
        return None, "Nama sparepart wajib diisi!"
    if len(nama) > 100:
        return None, "Nama sparepart maksimal 100 karakter!"
    if kategori not in KATEGORI:
        return None, "Kategori sparepart tidak valid!"
    if satuan not in SATUAN:
        return None, "Satuan sparepart tidak valid!"

    try:
        stok = int(request.form.get("stok", ""))
        stok_minimum = int(request.form.get("stok_minimum", ""))
        harga_beli = Decimal(request.form.get("harga_beli", ""))
        harga_jual = Decimal(request.form.get("harga_jual", ""))
    except (ValueError, InvalidOperation):
        return None, "Periksa kembali jumlah stok dan harga!"

    # Decimal menerima 'nan'/'inf'; keduanya bukan harga yang masuk akal.
    if not (harga_beli.is_finite() and harga_jual.is_finite()):
        return None, "Periksa kembali jumlah stok dan harga!"
    if min(stok, stok_minimum, harga_beli, harga_jual) < 0:
        return None, "Stok dan harga tidak boleh negatif!"

    return (nama, kategori, stok, stok_minimum,
            harga_beli, harga_jual, satuan), None


# MENAMPILKAN DATA SPAREPART
@sparepart_bp.route("/sparepart")
def index():
    keyword = request.args.get("keyword", "").strip()
    try:
        data = sparepart_model.semua(keyword)
        ringkasan = sparepart_model.ringkasan_stok()
        riwayat = sparepart_model.riwayat_terbaru(10)
    except Exception as error:
        print(f"Gagal mengambil data sparepart: {error}")
        return "Gagal mengambil data sparepart. Periksa koneksi database.", 500
    return render_template("sparepart/index.html", sparepart=data,
                           keyword=keyword, ringkasan=ringkasan,
                           riwayat_stok=riwayat)


# MENAMBAH SPAREPART
@sparepart_bp.route("/sparepart/tambah", methods=["GET", "POST"])
def tambah():
    if request.method == "POST":
        data, pesan = _ambil_form()
        if pesan:
            flash(pesan, "danger")
            return redirect(url_for("sparepart.tambah"))
        try:
            id_baru, _ = sparepart_model.tambah(*data)
            catat_riwayat_stok_baru(
                id_baru, data[2], data[2], "Stok awal",
                session.get("pengguna"))
        except Exception as error:
            print(f"Gagal menambahkan sparepart: {error}")
            flash("Sparepart gagal ditambahkan. Periksa kembali data dan koneksi database.", "danger")
            return redirect(url_for("sparepart.tambah"))
        flash("Sparepart berhasil ditambahkan!", "success")
        return redirect(url_for("sparepart.index"))

    return render_template("sparepart/tambah.html")


# MENGEDIT SPAREPART
@sparepart_bp.route("/sparepart/edit/<int:id>", methods=["GET", "POST"])
def edit(id):
    if request.method == "POST":
        data, pesan = _ambil_form()
        if pesan:
            flash(pesan, "danger")
            return redirect(url_for("sparepart.edit", id=id))
        try:
            lama = sparepart_model.cari(id)
            if lama is None:
                flash("Sparepart tidak ditemukan!", "warning")
                return redirect(url_for("sparepart.index"))
            sparepart_model.ubah(id, *data)
            selisih = data[2] - (lama.get("stok") or 0)
            if selisih != 0:
                catat_riwayat_stok_baru(
                    id, selisih, data[2],
                    "Penyesuaian stok (edit sparepart)",
                    session.get("pengguna"))
        except Exception as error:
            print(f"Gagal memperbarui sparepart: {error}")
            flash("Data sparepart gagal diperbarui.", "danger")
            return redirect(url_for("sparepart.edit", id=id))
        flash("Data sparepart berhasil diperbarui!", "success")
        return redirect(url_for("sparepart.index"))

    try:
        sparepart = sparepart_model.cari(id)
    except Exception as error:
        print(f"Gagal mencari sparepart: {error}")
        return "Gagal mengambil data sparepart. Periksa koneksi database.", 500

    if sparepart is None:
        flash("Sparepart tidak ditemukan!", "danger")
        return redirect(url_for("sparepart.index"))

    return render_template("sparepart/edit.html", sparepart=sparepart)


# MENGHAPUS SPAREPART
@sparepart_bp.route("/sparepart/hapus/<int:id>", methods=["POST"])
def hapus(id):
    try:
        _, jumlah_dihapus = sparepart_model.hapus(id)
        if jumlah_dihapus == 0:
            flash("Sparepart tidak ditemukan!", "warning")
        else:
            flash("Sparepart berhasil dihapus!", "success")
    except mysql.connector.IntegrityError:
        flash("Sparepart tidak bisa dihapus karena sudah digunakan dalam transaksi servis!",
              "danger")
    except Exception as error:
        print(f"Gagal menghapus sparepart: {error}")
        flash("Sparepart gagal dihapus karena terjadi kesalahan.", "danger")

    return redirect(url_for("sparepart.index"))
