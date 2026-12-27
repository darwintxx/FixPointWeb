from decimal import Decimal, InvalidOperation

from flask import Blueprint, render_template, request, redirect, url_for, flash
import mysql.connector

from models.teknisi import Teknisi

teknisi_bp = Blueprint("teknisi", __name__)
teknisi_model = Teknisi()

KEAHLIAN = ("Hardware HP", "Software HP", "Hardware Laptop",
            "Software Laptop", "Umum")
STATUS = ("Aktif", "Tidak Aktif")


def _ambil_form():
    return (
        request.form.get("nama_teknisi", "").strip(),
        request.form.get("no_telepon", "").strip(),
        request.form.get("keahlian", "").strip(),
        request.form.get("status", "").strip(),
        request.form.get("persen_komisi", "0").strip() or "0",
    )


def _persen_komisi(teks):
    """Persen komisi 0 sampai 100; koma desimal diterima (mis. 12,5)."""
    try:
        nilai = Decimal(teks.replace(",", "."))
    except InvalidOperation:
        return None
    if not nilai.is_finite() or nilai < 0 or nilai > 100:
        return None
    return nilai


def _valid(nama, telepon, keahlian, status, persen_komisi):
    if not nama or not keahlian:
        return "Nama dan keahlian wajib diisi!"
    if len(nama) > 100 or len(telepon) > 20:
        return "Nama maksimal 100 karakter dan nomor telepon maksimal 20 karakter!"
    if keahlian not in KEAHLIAN:
        return "Keahlian tidak valid!"
    if status not in STATUS:
        return "Status teknisi tidak valid!"
    if persen_komisi is None:
        return "Persen komisi harus antara 0 sampai 100!"
    return None


# MENAMPILKAN DATA TEKNISI
@teknisi_bp.route("/teknisi")
def index():
    keyword = request.args.get("keyword", "").strip()
    try:
        data = teknisi_model.semua(keyword)
    except Exception as error:
        print(f"Gagal mengambil data teknisi: {error}")
        return "Gagal mengambil data teknisi. Periksa koneksi database.", 500
    return render_template("teknisi/index.html", teknisi=data, keyword=keyword)


# MENAMBAH TEKNISI
@teknisi_bp.route("/teknisi/tambah", methods=["GET", "POST"])
def tambah():
    if request.method == "POST":
        nama, telepon, keahlian, status, persen_teks = _ambil_form()
        persen_komisi = _persen_komisi(persen_teks)
        pesan = _valid(nama, telepon, keahlian, status, persen_komisi)
        if pesan:
            flash(pesan, "danger")
            return redirect(url_for("teknisi.tambah"))
        try:
            teknisi_model.tambah(nama, telepon, keahlian, status,
                                 persen_komisi)
        except Exception as error:
            print(f"Gagal menambahkan teknisi: {error}")
            flash("Teknisi gagal ditambahkan. Periksa kembali data dan koneksi database.", "danger")
            return redirect(url_for("teknisi.tambah"))
        flash("Teknisi berhasil ditambahkan!", "success")
        return redirect(url_for("teknisi.index"))

    return render_template("teknisi/tambah.html")


# MENGEDIT TEKNISI
@teknisi_bp.route("/teknisi/edit/<int:id>", methods=["GET", "POST"])
def edit(id):
    if request.method == "POST":
        nama, telepon, keahlian, status, persen_teks = _ambil_form()
        persen_komisi = _persen_komisi(persen_teks)
        pesan = _valid(nama, telepon, keahlian, status, persen_komisi)
        if pesan:
            flash(pesan, "danger")
            return redirect(url_for("teknisi.edit", id=id))
        try:
            if teknisi_model.cari(id) is None:
                flash("Teknisi tidak ditemukan!", "warning")
                return redirect(url_for("teknisi.index"))
            teknisi_model.ubah(id, nama, telepon, keahlian, status,
                               persen_komisi)
        except Exception as error:
            print(f"Gagal memperbarui teknisi: {error}")
            flash("Data teknisi gagal diperbarui.", "danger")
            return redirect(url_for("teknisi.edit", id=id))
        flash("Data teknisi berhasil diperbarui!", "success")
        return redirect(url_for("teknisi.index"))

    try:
        teknisi = teknisi_model.cari(id)
    except Exception as error:
        print(f"Gagal mencari teknisi: {error}")
        return "Gagal mengambil data teknisi. Periksa koneksi database.", 500

    if teknisi is None:
        flash("Teknisi tidak ditemukan!", "danger")
        return redirect(url_for("teknisi.index"))

    return render_template("teknisi/edit.html", teknisi=teknisi)


# MENGHAPUS TEKNISI
@teknisi_bp.route("/teknisi/hapus/<int:id>", methods=["POST"])
def hapus(id):
    try:
        _, jumlah_dihapus = teknisi_model.hapus(id)
        if jumlah_dihapus == 0:
            flash("Teknisi tidak ditemukan!", "warning")
        else:
            flash("Teknisi berhasil dihapus!", "success")
    except mysql.connector.IntegrityError:
        flash("Teknisi tidak dapat dihapus karena masih memiliki riwayat servis!",
              "danger")
    except Exception as error:
        print(f"Gagal menghapus teknisi: {error}")
        flash("Teknisi gagal dihapus karena terjadi kesalahan.", "danger")

    return redirect(url_for("teknisi.index"))
