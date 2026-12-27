from flask import Blueprint, render_template, request, redirect, url_for, flash
import mysql.connector

from models.perangkat import Perangkat

perangkat_bp = Blueprint("perangkat", __name__)
perangkat_model = Perangkat()

JENIS = ("HP", "Laptop")


def _ambil_form():
    return (
        request.form.get("id_pelanggan", type=int),
        request.form.get("jenis_perangkat", "").strip(),
        request.form.get("merek", "").strip(),
        request.form.get("model", "").strip(),
        request.form.get("nomor_seri", "").strip(),
        request.form.get("kelengkapan", "").strip(),
        request.form.get("imei", "").strip(),
    )


def _valid(id_pelanggan, jenis, merek, model, nomor_seri, imei=''):
    if not id_pelanggan:
        return "Pilih pelanggan terlebih dahulu!"
    if jenis not in JENIS:
        return "Jenis perangkat tidak valid!"
    if not merek or not model:
        return "Merek dan model wajib diisi!"
    if len(merek) > 50 or len(model) > 100 or len(nomor_seri) > 100:
        return "Merek maksimal 50 karakter, model dan nomor seri maksimal 100 karakter!"
    if len(imei) > 32:
        return "IMEI maksimal 32 karakter!"
    return None


# MENAMPILKAN DATA PERANGKAT
@perangkat_bp.route("/perangkat")
def index():
    keyword = request.args.get("keyword", "").strip()
    try:
        data = perangkat_model.semua(keyword)
    except Exception as error:
        print(f"Gagal mengambil data perangkat: {error}")
        return "Gagal mengambil data perangkat. Periksa koneksi database.", 500
    return render_template("perangkat/index.html", perangkat=data, keyword=keyword)


# MENAMBAH PERANGKAT
@perangkat_bp.route("/perangkat/tambah", methods=["GET", "POST"])
def tambah():
    if request.method == "POST":
        id_pelanggan, jenis, merek, model, nomor_seri, kelengkapan, imei = _ambil_form()
        pesan = _valid(id_pelanggan, jenis, merek, model, nomor_seri, imei)
        if pesan:
            flash(pesan, "danger")
            return redirect(url_for("perangkat.tambah"))
        try:
            perangkat_model.tambah(id_pelanggan, jenis, merek, model,
                                   nomor_seri, kelengkapan, imei)
        except mysql.connector.IntegrityError:
            flash("Pelanggan yang dipilih tidak ditemukan!", "danger")
            return redirect(url_for("perangkat.tambah"))
        except Exception as error:
            print(f"Gagal menambahkan perangkat: {error}")
            flash("Perangkat gagal ditambahkan. Periksa kembali data dan koneksi database.", "danger")
            return redirect(url_for("perangkat.tambah"))
        flash("Perangkat berhasil ditambahkan!", "success")
        return redirect(url_for("perangkat.index"))

    try:
        pelanggan = perangkat_model.daftar_pelanggan()
    except Exception as error:
        print(f"Gagal mengambil daftar pelanggan: {error}")
        return "Gagal mengambil data pelanggan. Periksa koneksi database.", 500

    if not pelanggan:
        flash("Tambahkan pelanggan terlebih dahulu!", "warning")
        return redirect(url_for("pelanggan.tambah"))

    return render_template("perangkat/tambah.html", pelanggan=pelanggan)


# MENGEDIT PERANGKAT
@perangkat_bp.route("/perangkat/edit/<int:id>", methods=["GET", "POST"])
def edit(id):
    if request.method == "POST":
        id_pelanggan, jenis, merek, model, nomor_seri, kelengkapan, imei = _ambil_form()
        pesan = _valid(id_pelanggan, jenis, merek, model, nomor_seri, imei)
        if pesan:
            flash(pesan, "danger")
            return redirect(url_for("perangkat.edit", id=id))
        try:
            if perangkat_model.cari(id) is None:
                flash("Perangkat tidak ditemukan!", "warning")
                return redirect(url_for("perangkat.index"))
            perangkat_model.ubah(id, id_pelanggan, jenis, merek, model,
                                 nomor_seri, kelengkapan, imei)
        except mysql.connector.IntegrityError:
            flash("Pelanggan yang dipilih tidak ditemukan!", "danger")
            return redirect(url_for("perangkat.edit", id=id))
        except Exception as error:
            print(f"Gagal memperbarui perangkat: {error}")
            flash("Data perangkat gagal diperbarui.", "danger")
            return redirect(url_for("perangkat.edit", id=id))
        flash("Data perangkat berhasil diperbarui!", "success")
        return redirect(url_for("perangkat.index"))

    try:
        perangkat = perangkat_model.cari(id)
        pelanggan = perangkat_model.daftar_pelanggan()
    except Exception as error:
        print(f"Gagal mengambil data perangkat: {error}")
        return "Gagal mengambil data perangkat. Periksa koneksi database.", 500

    if perangkat is None:
        flash("Perangkat tidak ditemukan!", "danger")
        return redirect(url_for("perangkat.index"))

    return render_template("perangkat/edit.html",
                           perangkat=perangkat, pelanggan=pelanggan)


# MENGHAPUS PERANGKAT
@perangkat_bp.route("/perangkat/hapus/<int:id>", methods=["POST"])
def hapus(id):
    try:
        _, jumlah_dihapus = perangkat_model.hapus(id)
        if jumlah_dihapus == 0:
            flash("Perangkat tidak ditemukan!", "warning")
        else:
            flash("Perangkat berhasil dihapus!", "success")
    except mysql.connector.IntegrityError:
        flash("Perangkat tidak bisa dihapus karena memiliki riwayat servis!",
              "danger")
    except Exception as error:
        print(f"Gagal menghapus perangkat: {error}")
        flash("Perangkat gagal dihapus karena terjadi kesalahan.", "danger")

    return redirect(url_for("perangkat.index"))
