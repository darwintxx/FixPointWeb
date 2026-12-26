from flask import Blueprint, render_template, request, redirect, url_for, flash
import mysql.connector

from models.pelanggan import Pelanggan

pelanggan_bp = Blueprint("pelanggan", __name__)
pelanggan_model = Pelanggan()


# MENAMPILKAN DATA PELANGGAN
@pelanggan_bp.route("/pelanggan")
def index():
    keyword = request.args.get("keyword", "").strip()

    try:
        data_pelanggan = pelanggan_model.semua(keyword)
    except Exception as error:
        print(f"Gagal mengambil data pelanggan: {error}")
        return "Gagal mengambil data pelanggan. Periksa koneksi database.", 500

    return render_template(
        "pelanggan/index.html",
        pelanggan=data_pelanggan,
        keyword=keyword
    )


# MENAMBAH PELANGGAN
@pelanggan_bp.route("/pelanggan/tambah", methods=["GET", "POST"])
def tambah():
    if request.method == "POST":
        nama = request.form.get("nama", "").strip()
        no_telepon = request.form.get("no_telepon", "").strip()
        alamat = request.form.get("alamat", "").strip()

        if not nama or not no_telepon:
            flash("Nama dan nomor telepon wajib diisi!", "danger")
            return redirect(url_for("pelanggan.tambah"))

        if len(nama) > 100 or len(no_telepon) > 20:
            flash("Nama maksimal 100 karakter dan nomor telepon maksimal 20 karakter!", "danger")
            return redirect(url_for("pelanggan.tambah"))

        try:
            pelanggan_model.tambah(nama, no_telepon, alamat)
            flash("Pelanggan berhasil ditambahkan!", "success")
            return redirect(url_for("pelanggan.index"))
        except Exception as error:
            print(f"Gagal menambahkan pelanggan: {error}")
            flash("Pelanggan gagal ditambahkan. Periksa kembali data dan koneksi database.", "danger")
            return redirect(url_for("pelanggan.tambah"))

    return render_template("pelanggan/tambah.html")


# MENGEDIT PELANGGAN
@pelanggan_bp.route("/pelanggan/edit/<int:id>", methods=["GET", "POST"])
def edit(id):
    if request.method == "POST":
        nama = request.form.get("nama", "").strip()
        no_telepon = request.form.get("no_telepon", "").strip()
        alamat = request.form.get("alamat", "").strip()

        if not nama or not no_telepon:
            flash("Nama dan nomor telepon wajib diisi!", "danger")
            return redirect(url_for("pelanggan.edit", id=id))

        if len(nama) > 100 or len(no_telepon) > 20:
            flash("Nama maksimal 100 karakter dan nomor telepon maksimal 20 karakter!", "danger")
            return redirect(url_for("pelanggan.edit", id=id))

        try:
            if pelanggan_model.cari(id) is None:
                flash("Pelanggan tidak ditemukan!", "warning")
                return redirect(url_for("pelanggan.index"))
            pelanggan_model.ubah(id, nama, no_telepon, alamat)
            flash("Data pelanggan berhasil diperbarui!", "success")
            return redirect(url_for("pelanggan.index"))
        except Exception as error:
            print(f"Gagal memperbarui pelanggan: {error}")
            flash("Data pelanggan gagal diperbarui.", "danger")
            return redirect(url_for("pelanggan.edit", id=id))

    try:
        pelanggan = pelanggan_model.cari(id)
    except Exception as error:
        print(f"Gagal mencari pelanggan: {error}")
        return "Gagal mengambil data pelanggan. Periksa koneksi database.", 500

    if pelanggan is None:
        flash("Pelanggan tidak ditemukan!", "danger")
        return redirect(url_for("pelanggan.index"))

    return render_template("pelanggan/edit.html", pelanggan=pelanggan)


# MENGHAPUS PELANGGAN
@pelanggan_bp.route("/pelanggan/hapus/<int:id>", methods=["POST"])
def hapus(id):
    try:
        _, jumlah_dihapus = pelanggan_model.hapus(id)

        if jumlah_dihapus == 0:
            flash("Pelanggan tidak ditemukan!", "warning")
        else:
            flash("Pelanggan berhasil dihapus!", "success")

    except mysql.connector.IntegrityError:
        flash(
            "Pelanggan tidak bisa dihapus karena masih memiliki data perangkat!",
            "danger"
        )
    except Exception as error:
        print(f"Gagal menghapus pelanggan: {error}")
        flash("Pelanggan gagal dihapus karena terjadi kesalahan.", "danger")

    return redirect(url_for("pelanggan.index"))
