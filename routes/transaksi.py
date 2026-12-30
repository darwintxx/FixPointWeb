
import os
import uuid

from flask import (Blueprint, abort, current_app, flash, redirect,
                   render_template, request, send_file, session, url_for)

from connection import get_connection
from models.base_model import pola_pencarian
from models.fitur import (METODE_BAYAR, boleh, catat_riwayat_status,
                          peran_aman,
                          catat_riwayat_stok, daftar_pembayaran,
                          info_garansi, ringkasan_bayar, tautan_wa,
                          tautan_wa_persetujuan, total_dibayar,
                          total_tagihan, validasi_pola_kunci,
                          validasi_tanda_tangan)
from routes.persetujuan import persetujuan_terbaru
from models.kode_qr import qr_cek_nota, url_cek_nota
from keamanan import (dekripsi_pola_kunci, enkripsi_pola_kunci,
                             jenis_gambar)
from models.transaksi import snapshot_komisi
from datetime import date
from decimal import Decimal, InvalidOperation

EKSTENSI_FOTO = {"jpg", "jpeg", "png", "webp"}
MAKS_FOTO = 5 * 1024 * 1024

transaksi_bp = Blueprint("transaksi", __name__)

STATUS_SERVIS = [
    "Menunggu",
    "Diproses",
    "Menunggu Sparepart",
    "Selesai",
    "Diambil",
    "Dibatalkan"
]

# Status akhir: unit sudah diambil pemilik atau servis dibatalkan.
# Status & sparepart transaksi seperti ini tidak diubah lagi;
# bila salah catat, hapus transaksinya (stok sparepart kembali).
STATUS_FINAL = ("Diambil", "Dibatalkan")


def _folder_foto_privat():
    """Folder foto unit di luar static publik.

    Bisa diarahkan lewat env FOTO_UPLOAD_DIR (mis. volume persisten).
    Bawaan: folder uploads_private di root project, yang tidak
    disajikan Flask sebagai file statis.
    """
    folder = os.getenv("FOTO_UPLOAD_DIR", "").strip()
    if not folder:
        folder = os.path.join(current_app.root_path, "uploads_private")
    os.makedirs(folder, exist_ok=True)
    return folder


def _path_foto(nama_file):
    """Cari foto di folder privat, lalu fallback folder lama.

    Foto lama di static/uploads tetap terbaca lewat route login,
    tetapi akses langsung /static/uploads/... diblokir di app.py.
    """
    nama = os.path.basename(nama_file or "")
    if not nama:
        return None
    kandidat = [
        os.path.join(_folder_foto_privat(), nama),
        os.path.join(current_app.static_folder, "uploads", nama),
    ]
    for path in kandidat:
        if os.path.isfile(path):
            return path
    return None


def _hapus_berkas_foto(nama_file):
    nama = os.path.basename(nama_file or "")
    for folder in (_folder_foto_privat(),
                   os.path.join(current_app.static_folder, "uploads")):
        try:
            os.remove(os.path.join(folder, nama))
        except OSError:
            pass


# MENAMPILKAN TRANSAKSI
@transaksi_bp.route("/transaksi")
def index():
    conn = get_connection()

    if conn is None:
        return "Koneksi database gagal!", 500

    cursor = conn.cursor(dictionary=True)

    keyword = request.args.get("keyword", "")

    cursor.execute("""
        SELECT
            ts.*,
            p.jenis_perangkat,
            p.merek,
            p.model,
            pl.nama AS nama_pelanggan,
            pl.no_telepon,
            t.nama_teknisi,
            ts.biaya_jasa + COALESCE((
                SELECT SUM(ds.subtotal) FROM detail_sparepart ds
                WHERE ds.id_servis = ts.id_servis), 0) AS total_biaya,
            COALESCE((
                SELECT SUM(pb.jumlah) FROM pembayaran pb
                WHERE pb.id_servis = ts.id_servis), 0) AS total_dibayar

        FROM transaksi_servis ts

        JOIN perangkat p
            ON ts.id_perangkat = p.id_perangkat

        JOIN pelanggan pl
            ON p.id_pelanggan = pl.id_pelanggan

        JOIN teknisi t
            ON ts.id_teknisi = t.id_teknisi

        WHERE pl.nama LIKE %s ESCAPE '!'
        OR p.merek LIKE %s ESCAPE '!'
        OR p.model LIKE %s ESCAPE '!'
        OR ts.status_servis LIKE %s ESCAPE '!'

        ORDER BY ts.id_servis DESC
    """, (
        pola_pencarian(keyword),
        pola_pencarian(keyword),
        pola_pencarian(keyword),
        pola_pencarian(keyword)
    ))

    data = cursor.fetchall()

    cursor.close()
    conn.close()

    for baris in data:
        baris.pop("pola_kunci", None)
        ringkas = ringkasan_bayar(baris.get("total_biaya"),
                                  baris.get("total_dibayar"))
        baris["sisa_bayar"] = ringkas["sisa"]
        baris["status_bayar"] = ringkas["status_bayar"]
        baris["wa_link"] = tautan_wa(
            baris, ringkas["total"], ringkas["sisa"],
            url_cek_nota=url_cek_nota(baris["id_servis"]))

    return render_template(
        "transaksi/index.html",
        transaksi=data,
        keyword=keyword
    )


# MENAMBAH TRANSAKSI
@transaksi_bp.route("/transaksi/tambah", methods=["GET", "POST"])
def tambah():

    conn = get_connection()

    if conn is None:
        return "Koneksi database gagal!", 500

    cursor = conn.cursor(dictionary=True)

    if request.method == "POST":

        id_perangkat = request.form.get("id_perangkat", type=int)
        id_teknisi = request.form.get("id_teknisi", type=int)
        keluhan = request.form.get("keluhan", "").strip()
        diagnosa = request.form.get("diagnosa", "").strip()
        tanggal_masuk = request.form.get("tanggal_masuk", "").strip()
        estimasi_selesai = request.form.get("estimasi_selesai", "").strip() or None
        biaya_jasa = request.form.get("biaya_jasa", "").strip() or "0"
        garansi_hari = request.form.get("garansi_hari", "30").strip() or "30"
        uang_muka = request.form.get("uang_muka", "").strip() or "0"
        metode_dp = request.form.get("metode_uang_muka", "Tunai").strip()
        # Penerimaan unit (opsional): IMEI, tanda tangan, pola kunci.
        imei = request.form.get("imei", "").strip()
        tanda_tangan_mentah = request.form.get("tanda_tangan", "")
        pola_mentah = request.form.get("pola_kunci", "")

        if not id_perangkat or not id_teknisi:
            flash("Pilih perangkat dan teknisi terlebih dahulu!", "danger")

        elif not keluhan or not tanggal_masuk:
            flash("Keluhan dan tanggal masuk wajib diisi!", "danger")

        else:
            try:
                biaya_jasa = Decimal(biaya_jasa)
                uang_muka = Decimal(uang_muka)
                garansi_hari = int(garansi_hari)

                if not biaya_jasa.is_finite() or biaya_jasa < 0:
                    raise ValueError("Biaya tidak boleh negatif")
                if not uang_muka.is_finite() or uang_muka < 0:
                    raise ValueError("Uang muka tidak boleh negatif")
                if garansi_hari < 0 or garansi_hari > 3650:
                    raise ValueError("Garansi tidak masuk akal")
                if metode_dp not in METODE_BAYAR:
                    metode_dp = "Tunai"

                if len(imei) > 32:
                    raise ValueError("IMEI maksimal 32 karakter")
                tanda_tangan = validasi_tanda_tangan(tanda_tangan_mentah)
                pola_kunci = enkripsi_pola_kunci(
                    validasi_pola_kunci(pola_mentah))

                masuk = date.fromisoformat(tanggal_masuk)
                if estimasi_selesai:
                    estimasi = date.fromisoformat(estimasi_selesai)
                    if estimasi < masuk:
                        raise ValueError("Estimasi tidak boleh sebelum tanggal masuk")

                cursor.execute("""
                    INSERT INTO transaksi_servis
                    (
                        id_perangkat,
                        id_teknisi,
                        keluhan,
                        diagnosa,
                        tanggal_masuk,
                        estimasi_selesai,
                        biaya_jasa,
                        status_servis,
                        garansi_hari,
                        tanda_tangan,
                        pola_kunci
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """, (
                    id_perangkat,
                    id_teknisi,
                    keluhan,
                    diagnosa,
                    tanggal_masuk,
                    estimasi_selesai,
                    biaya_jasa,
                    "Menunggu",
                    garansi_hari,
                    tanda_tangan,
                    pola_kunci
                ))
                if imei:
                    # IMEI dicatat di perangkat supaya ikut servis
                    # berikutnya; hanya ditimpa bila diisi di form ini.
                    cursor.execute(
                        "UPDATE perangkat SET imei = %s "
                        "WHERE id_perangkat = %s",
                        (imei, id_perangkat))
                id_baru = cursor.lastrowid
                catat_riwayat_status(
                    cursor, id_baru, None, "Menunggu",
                    "Transaksi diterima", session.get("pengguna"))
                if uang_muka > 0:
                    cursor.execute("""
                        INSERT INTO pembayaran
                            (id_servis, jumlah, metode, keterangan,
                             dibuat_oleh)
                        VALUES (%s, %s, %s, %s, %s)
                    """, (id_baru, uang_muka, metode_dp,
                           "Uang muka (DP)", session.get("pengguna")))

                conn.commit()
                cursor.close()
                conn.close()

                flash("Transaksi servis berhasil ditambahkan!", "success")
                return redirect(url_for("transaksi.index"))

            except (ValueError, TypeError, InvalidOperation) as pesan:
                teks = str(pesan)
                if any(k in teks for k in
                       ("Tanda tangan", "Pola kunci", "IMEI")):
                    flash(teks, "danger")
                else:
                    flash("Periksa kembali biaya dan tanggal yang dimasukkan!", "danger")

            except Exception as e:
                conn.rollback()
                print(f"Gagal menyimpan transaksi: {e}")
                flash("Gagal menyimpan transaksi. Periksa perangkat, teknisi, "
                      "dan koneksi database.", "danger")

    cursor.execute("""
        SELECT
            p.id_perangkat,
            p.jenis_perangkat,
            p.merek,
            p.model,
            pl.nama AS nama_pelanggan
        FROM perangkat p
        JOIN pelanggan pl
            ON p.id_pelanggan = pl.id_pelanggan
        ORDER BY pl.nama
    """)

    perangkat = cursor.fetchall()

    cursor.execute("""
        SELECT * FROM teknisi
        WHERE status = 'Aktif'
        ORDER BY nama_teknisi
    """)

    teknisi = cursor.fetchall()

    cursor.close()
    conn.close()

    if not perangkat:
        flash("Daftarkan perangkat terlebih dahulu!", "warning")
        return redirect(url_for("perangkat.index"))

    if not teknisi:
        flash("Daftarkan teknisi aktif terlebih dahulu!", "warning")
        return redirect(url_for("teknisi.index"))

    return render_template(
        "transaksi/tambah.html",
        perangkat=perangkat,
        teknisi=teknisi,
        tanggal_hari_ini=date.today().isoformat()
    )


# MEMPERBARUI STATUS SERVIS
@transaksi_bp.route(
    "/transaksi/status/<int:id>",
    methods=["POST"]
)
def update_status(id):

    status = request.form.get("status_servis", "")

    if status not in STATUS_SERVIS:
        flash("Status servis tidak valid!", "danger")
        return redirect(url_for("transaksi.index"))

    conn = get_connection()

    if conn is None:
        return "Koneksi database gagal!", 500

    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT * FROM transaksi_servis
        WHERE id_servis = %s
    """, (id,))

    transaksi = cursor.fetchone()

    if transaksi is None:
        cursor.close()
        conn.close()
        flash("Transaksi tidak ditemukan!", "danger")
        return redirect(url_for("transaksi.index"))

    if transaksi["status_servis"] in STATUS_FINAL:
        cursor.close()
        conn.close()
        flash(
            f"Transaksi sudah berstatus {transaksi['status_servis']} "
            "dan tidak bisa diubah lagi.",
            "warning"
        )
        return redirect(url_for("transaksi.index"))

    tanggal_selesai = None

    if status == "Selesai":
        tanggal_selesai = date.today()
    elif status == "Diambil":
        # Tanggal selesai adalah saat pekerjaan tuntas, bukan saat diambil.
        tanggal_selesai = transaksi.get("tanggal_selesai") or date.today()

    cursor.execute("""
        UPDATE transaksi_servis
        SET status_servis = %s,
            tanggal_selesai = %s
        WHERE id_servis = %s
    """, (status, tanggal_selesai, id))

    # Komisi dikunci saat pertama kali Selesai/Diambil; mengubah persen
    # teknisi sesudahnya tidak mengubah riwayat (lihat laporan).
    snapshot_komisi(cursor, transaksi, status)

    if status != transaksi["status_servis"]:
        catat_riwayat_status(
            cursor, id, transaksi["status_servis"], status,
            request.form.get("catatan", "").strip()[:255] or None,
            session.get("pengguna"))

    conn.commit()

    cursor.close()
    conn.close()

    flash("Status servis berhasil diperbarui!", "success")

    return redirect(url_for("transaksi.index"))




# MENAMBAHKAN SPAREPART KE TRANSAKSI SERVIS
@transaksi_bp.route(
    "/transaksi/detail/<int:id>/tambah-sparepart",
    methods=["POST"]
)
def tambah_sparepart(id):
    conn = get_connection()

    if conn is None:
        return "Koneksi database gagal!", 500

    cursor = None

    try:
        id_sparepart = request.form.get("id_sparepart", type=int)
        jumlah = request.form.get("jumlah", type=int)

        if not id_sparepart or not jumlah or jumlah <= 0:
            flash("Pilih sparepart dan masukkan jumlah minimal 1!", "danger")
            return redirect(url_for("transaksi.detail", id=id))

        cursor = conn.cursor(dictionary=True)
        conn.start_transaction()

        # Pastikan transaksi servis memang ada.
        cursor.execute("""
            SELECT id_servis, status_servis
            FROM transaksi_servis
            WHERE id_servis = %s
            FOR UPDATE
        """, (id,))
        transaksi = cursor.fetchone()

        if transaksi is None:
            conn.rollback()
            flash("Transaksi servis tidak ditemukan!", "danger")
            return redirect(url_for("transaksi.index"))

        if transaksi["status_servis"] in STATUS_FINAL:
            conn.rollback()
            flash(
                f"Transaksi sudah berstatus {transaksi['status_servis']}, "
                "sparepart tidak bisa ditambahkan lagi.",
                "warning"
            )
            return redirect(url_for("transaksi.detail", id=id))

        # Kunci baris sparepart agar stok tidak dipakai bersamaan melebihi jumlahnya.
        cursor.execute("""
            SELECT id_sparepart, nama_sparepart, stok, harga_beli, harga_jual
            FROM sparepart
            WHERE id_sparepart = %s
            FOR UPDATE
        """, (id_sparepart,))
        sparepart = cursor.fetchone()

        if sparepart is None:
            conn.rollback()
            flash("Sparepart tidak ditemukan!", "danger")
            return redirect(url_for("transaksi.detail", id=id))

        if sparepart["stok"] < jumlah:
            conn.rollback()
            flash(
                f"Stok {sparepart['nama_sparepart']} tidak cukup. "
                f"Stok tersedia: {sparepart['stok']}.",
                "danger"
            )
            return redirect(url_for("transaksi.detail", id=id))

        harga_satuan = Decimal(str(sparepart["harga_jual"] or 0))
        # Snapshot harga beli saat dipakai, untuk modal di laporan.
        harga_beli_satuan = Decimal(str(sparepart.get("harga_beli") or 0))
        subtotal = harga_satuan * jumlah

        cursor.execute("""
            INSERT INTO detail_sparepart
                (id_servis, id_sparepart, jumlah, harga_satuan,
                 harga_beli_satuan, subtotal)
            VALUES (%s, %s, %s, %s, %s, %s)
        """, (id, id_sparepart, jumlah, harga_satuan, harga_beli_satuan,
              subtotal))

        cursor.execute("""
            UPDATE sparepart
            SET stok = stok - %s
            WHERE id_sparepart = %s
        """, (jumlah, id_sparepart))
        catat_riwayat_stok(
            cursor, id_sparepart, -jumlah, sparepart["stok"] - jumlah,
            f"Dipakai servis #{id}", session.get("pengguna"))

        conn.commit()
        flash("Sparepart berhasil ditambahkan dan stok telah diperbarui!", "success")

    except Exception as error:
        conn.rollback()
        print(f"Gagal menambahkan sparepart: {error}")
        flash("Gagal menambahkan sparepart. Periksa kembali data dan koneksi database.", "danger")

    finally:
        if cursor is not None:
            cursor.close()
        conn.close()

    return redirect(url_for("transaksi.detail", id=id))


# MELIHAT DETAIL TRANSAKSI SERVIS
@transaksi_bp.route("/transaksi/detail/<int:id>")
def detail(id):
    conn = get_connection()

    if conn is None:
        return "Koneksi database gagal!", 500

    cursor = None

    try:
        cursor = conn.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                ts.*,
                p.jenis_perangkat,
                p.merek,
                p.model,
                p.nomor_seri,
                p.imei,
                pl.nama AS nama_pelanggan,
                pl.no_telepon,
                t.nama_teknisi
            FROM transaksi_servis ts
            JOIN perangkat p ON ts.id_perangkat = p.id_perangkat
            JOIN pelanggan pl ON p.id_pelanggan = pl.id_pelanggan
            JOIN teknisi t ON ts.id_teknisi = t.id_teknisi
            WHERE ts.id_servis = %s
        """, (id,))

        transaksi = cursor.fetchone()

        if transaksi is None:
            flash("Transaksi servis tidak ditemukan!", "warning")
            return redirect(url_for("transaksi.index"))

        # Pola kunci hanya untuk admin/teknisi. Untuk kasir nilainya
        # dibuang sebelum render, bukan hanya disembunyikan di HTML.
        if boleh(peran_aman(session.get("peran")), "pola_kunci"):
            transaksi["pola_kunci"] = dekripsi_pola_kunci(
                transaksi.get("pola_kunci"))
        else:
            transaksi["pola_kunci"] = None

        cursor.execute("""
            SELECT
                ds.id_detail,
                ds.jumlah,
                ds.harga_satuan,
                ds.subtotal,
                s.nama_sparepart,
                s.satuan
            FROM detail_sparepart ds
            JOIN sparepart s ON ds.id_sparepart = s.id_sparepart
            WHERE ds.id_servis = %s
            ORDER BY ds.id_detail ASC
        """, (id,))

        sparepart_digunakan = cursor.fetchall()

        total_sparepart = sum(
            (item["subtotal"] or Decimal("0.00") for item in sparepart_digunakan),
            Decimal("0.00")
        )
        biaya_jasa = transaksi.get("biaya_jasa") or Decimal("0.00")
        total_biaya = biaya_jasa + total_sparepart

        cursor.execute("""
            SELECT
                id_sparepart,
                nama_sparepart,
                stok,
                harga_jual,
                satuan
            FROM sparepart
            WHERE stok > 0
            ORDER BY nama_sparepart ASC
        """)
        daftar_sparepart = cursor.fetchall()

        pembayaran = daftar_pembayaran(cursor, id)
        bayar = ringkasan_bayar(total_biaya, total_dibayar(cursor, id))

        cursor.execute("""
            SELECT * FROM riwayat_status WHERE id_servis = %s
            ORDER BY id_riwayat DESC
        """, (id,))
        riwayat = cursor.fetchall()

        cursor.execute("""
            SELECT * FROM foto_transaksi WHERE id_servis = %s
            ORDER BY id_foto ASC
        """, (id,))
        foto = cursor.fetchall()

        persetujuan = persetujuan_terbaru(cursor, id)
        link_persetujuan = session.get(f"link_persetujuan_{id}")
        wa_persetujuan = None
        if link_persetujuan and persetujuan and \
                persetujuan["status"] == "menunggu":
            wa_persetujuan = tautan_wa_persetujuan(
                transaksi, link_persetujuan,
                persetujuan["estimasi_total"])
        else:
            link_persetujuan = None

        url_qr, qr_data_uri = qr_cek_nota(id)
        return render_template(
            "transaksi/detail.html",
            transaksi=transaksi,
            sparepart_digunakan=sparepart_digunakan,
            daftar_sparepart=daftar_sparepart,
            total_sparepart=total_sparepart,
            total_biaya=total_biaya,
            pembayaran=pembayaran,
            bayar=bayar,
            metode_bayar=METODE_BAYAR,
            garansi=info_garansi(transaksi),
            riwayat=riwayat,
            foto=foto,
            wa_link=tautan_wa(
                transaksi, total_biaya, bayar["sisa"],
                url_cek_nota=url_qr),
            url_cek_nota=url_qr,
            qr_cek_nota=qr_data_uri,
            persetujuan=persetujuan,
            link_persetujuan=link_persetujuan,
            wa_persetujuan=wa_persetujuan
        )

    except Exception as error:
        print(f"Gagal membuka detail transaksi: {error}")
        return "Terjadi kesalahan saat membuka detail transaksi. " \
               "Periksa koneksi database.", 500

    finally:
        if cursor is not None:
            cursor.close()
        conn.close()


# MENGHAPUS TRANSAKSI SERVIS (stok sparepart yang terpakai dikembalikan)
@transaksi_bp.route("/transaksi/hapus/<int:id>", methods=["POST"])
def hapus(id):
    conn = get_connection()

    if conn is None:
        return "Koneksi database gagal!", 500

    cursor = None
    try:
        cursor = conn.cursor(dictionary=True)
        conn.start_transaction()

        cursor.execute("""
            SELECT id_servis FROM transaksi_servis
            WHERE id_servis = %s FOR UPDATE
        """, (id,))
        if cursor.fetchone() is None:
            conn.rollback()
            flash("Transaksi servis tidak ditemukan!", "warning")
            return redirect(url_for("transaksi.index"))

        # Kembalikan stok setiap sparepart yang dipakai transaksi ini.
        cursor.execute("""
            SELECT id_sparepart, jumlah FROM detail_sparepart
            WHERE id_servis = %s
        """, (id,))
        for item in cursor.fetchall():
            cursor.execute(
                "SELECT stok FROM sparepart WHERE id_sparepart = %s",
                (item["id_sparepart"],))
            baris_stok = cursor.fetchone()
            cursor.execute("""
                UPDATE sparepart SET stok = stok + %s
                WHERE id_sparepart = %s
            """, (item["jumlah"], item["id_sparepart"]))
            if baris_stok is not None:
                catat_riwayat_stok(
                    cursor, item["id_sparepart"], item["jumlah"],
                    baris_stok["stok"] + item["jumlah"],
                    f"Servis #{id} dihapus, stok kembali",
                    session.get("pengguna"))

        cursor.execute(
            "SELECT nama_file FROM foto_transaksi WHERE id_servis = %s",
            (id,))
        berkas_foto = [b["nama_file"] for b in cursor.fetchall()]

        cursor.execute(
            "DELETE FROM detail_sparepart WHERE id_servis = %s", (id,))
        cursor.execute(
            "DELETE FROM transaksi_servis WHERE id_servis = %s", (id,))
        conn.commit()
        for nama in berkas_foto:
            _hapus_berkas_foto(nama)
        flash("Transaksi servis berhasil dihapus dan stok sparepart "
              "telah dikembalikan!", "success")

    except Exception as error:
        conn.rollback()
        print(f"Gagal menghapus transaksi: {error}")
        flash("Transaksi gagal dihapus karena terjadi kesalahan.", "danger")

    finally:
        if cursor is not None:
            cursor.close()
        conn.close()

    return redirect(url_for("transaksi.index"))


# MELEPAS SPAREPART DARI TRANSAKSI (stok dikembalikan)
@transaksi_bp.route(
    "/transaksi/detail/<int:id>/hapus-sparepart/<int:id_detail>",
    methods=["POST"]
)
def hapus_sparepart(id, id_detail):
    conn = get_connection()

    if conn is None:
        return "Koneksi database gagal!", 500

    cursor = None
    try:
        cursor = conn.cursor(dictionary=True)
        conn.start_transaction()

        cursor.execute("""
            SELECT status_servis FROM transaksi_servis
            WHERE id_servis = %s FOR UPDATE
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
                "sparepart tidak bisa dilepas lagi.",
                "warning"
            )
            return redirect(url_for("transaksi.detail", id=id))

        cursor.execute("""
            SELECT id_sparepart, jumlah FROM detail_sparepart
            WHERE id_detail = %s AND id_servis = %s FOR UPDATE
        """, (id_detail, id))
        item = cursor.fetchone()
        if item is None:
            conn.rollback()
            flash("Sparepart pada transaksi ini tidak ditemukan!", "warning")
            return redirect(url_for("transaksi.detail", id=id))

        cursor.execute(
            "SELECT stok FROM sparepart WHERE id_sparepart = %s",
            (item["id_sparepart"],))
        baris_stok = cursor.fetchone()
        cursor.execute("""
            UPDATE sparepart SET stok = stok + %s
            WHERE id_sparepart = %s
        """, (item["jumlah"], item["id_sparepart"]))
        if baris_stok is not None:
            catat_riwayat_stok(
                cursor, item["id_sparepart"], item["jumlah"],
                baris_stok["stok"] + item["jumlah"],
                f"Dilepas dari servis #{id}", session.get("pengguna"))
        cursor.execute(
            "DELETE FROM detail_sparepart WHERE id_detail = %s", (id_detail,))
        conn.commit()
        flash("Sparepart dilepas dan stok telah dikembalikan!", "success")

    except Exception as error:
        conn.rollback()
        print(f"Gagal melepas sparepart: {error}")
        flash("Sparepart gagal dilepas karena terjadi kesalahan.", "danger")

    finally:
        if cursor is not None:
            cursor.close()
        conn.close()

    return redirect(url_for("transaksi.detail", id=id))


# MENGEDIT TRANSAKSI SERVIS
@transaksi_bp.route("/transaksi/edit/<int:id>", methods=["GET", "POST"])
def edit(id):
    conn = get_connection()

    if conn is None:
        return "Koneksi database gagal!", 500

    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute(
            "SELECT * FROM transaksi_servis WHERE id_servis = %s", (id,))
        transaksi = cursor.fetchone()

        if transaksi is None:
            flash("Transaksi servis tidak ditemukan!", "warning")
            return redirect(url_for("transaksi.index"))

        if transaksi["status_servis"] in STATUS_FINAL:
            flash(
                f"Transaksi sudah berstatus {transaksi['status_servis']} "
                "dan tidak bisa diedit lagi.",
                "warning"
            )
            return redirect(url_for("transaksi.detail", id=id))

        if request.method == "POST":
            id_perangkat = request.form.get("id_perangkat", type=int)
            id_teknisi = request.form.get("id_teknisi", type=int)
            keluhan = request.form.get("keluhan", "").strip()
            diagnosa = request.form.get("diagnosa", "").strip()
            tanggal_masuk = request.form.get("tanggal_masuk", "").strip()
            estimasi_selesai = request.form.get(
                "estimasi_selesai", "").strip() or None
            biaya_jasa = request.form.get("biaya_jasa", "").strip() or "0"
            garansi_hari = request.form.get(
                "garansi_hari", "30").strip() or "30"

            try:
                if not id_perangkat or not id_teknisi:
                    raise ValueError("Pilih perangkat dan teknisi terlebih dahulu!")
                if not keluhan or not tanggal_masuk:
                    raise ValueError("Keluhan dan tanggal masuk wajib diisi!")
                biaya_jasa = Decimal(biaya_jasa)
                garansi_hari = int(garansi_hari)
                if not biaya_jasa.is_finite() or biaya_jasa < 0:
                    raise ValueError("Biaya jasa tidak boleh negatif!")
                if garansi_hari < 0 or garansi_hari > 3650:
                    raise ValueError("Garansi tidak masuk akal!")

                masuk = date.fromisoformat(tanggal_masuk)
                if estimasi_selesai and date.fromisoformat(estimasi_selesai) < masuk:
                    raise ValueError(
                        "Estimasi selesai tidak boleh sebelum tanggal masuk!")
            except (ValueError, InvalidOperation) as pesan:
                flash(str(pesan) if str(pesan) else
                      "Periksa kembali biaya dan tanggal yang dimasukkan!",
                      "danger")
                return redirect(url_for("transaksi.edit", id=id))

            try:
                cursor.execute("""
                    UPDATE transaksi_servis
                    SET id_perangkat = %s, id_teknisi = %s, keluhan = %s,
                        diagnosa = %s, tanggal_masuk = %s,
                        estimasi_selesai = %s, biaya_jasa = %s,
                        garansi_hari = %s
                    WHERE id_servis = %s
                """, (id_perangkat, id_teknisi, keluhan, diagnosa,
                      tanggal_masuk, estimasi_selesai, biaya_jasa,
                      garansi_hari, id))
                conn.commit()
            except Exception as error:
                conn.rollback()
                print(f"Gagal memperbarui transaksi: {error}")
                flash("Transaksi gagal diperbarui. Periksa perangkat, "
                      "teknisi, dan koneksi database.", "danger")
                return redirect(url_for("transaksi.edit", id=id))

            flash("Transaksi servis berhasil diperbarui!", "success")
            return redirect(url_for("transaksi.detail", id=id))

        cursor.execute("""
            SELECT p.id_perangkat, p.jenis_perangkat, p.merek, p.model,
                   pl.nama AS nama_pelanggan
            FROM perangkat p
            JOIN pelanggan pl ON p.id_pelanggan = pl.id_pelanggan
            ORDER BY pl.nama
        """)
        perangkat = cursor.fetchall()

        # Teknisi yang sedang menangani tetap ditampilkan walau kini
        # berstatus Tidak Aktif, supaya pilihan tidak hilang saat edit.
        cursor.execute("""
            SELECT * FROM teknisi
            WHERE status = 'Aktif' OR id_teknisi = %s
            ORDER BY nama_teknisi
        """, (transaksi["id_teknisi"],))
        teknisi = cursor.fetchall()

        return render_template("transaksi/edit.html", transaksi=transaksi,
                               perangkat=perangkat, teknisi=teknisi)

    finally:
        cursor.close()
        conn.close()


# MENAMBAH PEMBAYARAN (DP / PELUNASAN) KE TRANSAKSI
@transaksi_bp.route("/transaksi/detail/<int:id>/pembayaran", methods=["POST"])
def tambah_pembayaran(id):
    conn = get_connection()
    if conn is None:
        return "Koneksi database gagal!", 500
    cursor = None
    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            "SELECT * FROM transaksi_servis WHERE id_servis = %s", (id,))
        transaksi = cursor.fetchone()
        if transaksi is None:
            flash("Transaksi servis tidak ditemukan!", "warning")
            return redirect(url_for("transaksi.index"))

        try:
            jumlah = Decimal(request.form.get("jumlah", "").strip())
        except InvalidOperation:
            jumlah = Decimal("0")
        metode = request.form.get("metode", "Tunai").strip()
        keterangan = request.form.get("keterangan", "").strip()[:255]

        ringkas = ringkasan_bayar(total_tagihan(cursor, transaksi),
                                  total_dibayar(cursor, id))
        if not jumlah.is_finite() or jumlah <= 0:
            flash("Jumlah pembayaran harus lebih dari Rp 0.", "danger")
        elif metode not in METODE_BAYAR:
            flash("Metode pembayaran tidak valid.", "danger")
        elif ringkas["sisa"] <= 0:
            flash("Transaksi ini sudah lunas, tidak ada sisa tagihan.",
                  "warning")
        elif jumlah > ringkas["sisa"]:
            flash(f"Pembayaran melebihi sisa tagihan "
                  f"({ringkas['sisa']:,.0f}).".replace(",", "."),
                  "danger")
        else:
            cursor.execute(
                """INSERT INTO pembayaran
                       (id_servis, jumlah, metode, keterangan, dibuat_oleh)
                   VALUES (%s, %s, %s, %s, %s)""",
                (id, jumlah, metode, keterangan or None,
                 session.get("pengguna")))
            conn.commit()
            flash("Pembayaran berhasil dicatat!", "success")
    except Exception as error:
        conn.rollback()
        print(f"Gagal mencatat pembayaran: {error}")
        flash("Pembayaran gagal dicatat. Periksa koneksi database.",
              "danger")
    finally:
        if cursor is not None:
            cursor.close()
        conn.close()
    return redirect(url_for("transaksi.detail", id=id))


# MENGHAPUS PEMBAYARAN (salah catat)
@transaksi_bp.route(
    "/transaksi/detail/<int:id>/pembayaran/<int:id_pembayaran>/hapus",
    methods=["POST"])
def hapus_pembayaran(id, id_pembayaran):
    conn = get_connection()
    if conn is None:
        return "Koneksi database gagal!", 500
    cursor = None
    try:
        cursor = conn.cursor()
        cursor.execute(
            """DELETE FROM pembayaran
               WHERE id_pembayaran = %s AND id_servis = %s""",
            (id_pembayaran, id))
        conn.commit()
        if cursor.rowcount:
            flash("Pembayaran berhasil dihapus!", "success")
        else:
            flash("Pembayaran tidak ditemukan.", "warning")
    except Exception as error:
        conn.rollback()
        print(f"Gagal menghapus pembayaran: {error}")
        flash("Pembayaran gagal dihapus.", "danger")
    finally:
        if cursor is not None:
            cursor.close()
        conn.close()
    return redirect(url_for("transaksi.detail", id=id))


# MENGUNGGAH FOTO KONDISI UNIT
@transaksi_bp.route("/transaksi/detail/<int:id>/foto", methods=["POST"])
def tambah_foto(id):
    berkas = request.files.get("foto")
    jenis = request.form.get("jenis", "diterima").strip()
    keterangan = request.form.get("keterangan", "").strip()[:255]
    if jenis not in ("diterima", "selesai"):
        jenis = "diterima"
    if berkas is None or not berkas.filename:
        flash("Pilih file foto terlebih dahulu.", "danger")
        return redirect(url_for("transaksi.detail", id=id))
    ekstensi = berkas.filename.rsplit(".", 1)[-1].lower() \
        if "." in berkas.filename else ""
    if ekstensi not in EKSTENSI_FOTO:
        flash("Foto harus berformat JPG, PNG, atau WebP.", "danger")
        return redirect(url_for("transaksi.detail", id=id))
    isi = berkas.read(MAKS_FOTO + 1)
    if len(isi) > MAKS_FOTO:
        flash("Ukuran foto maksimal 5 MB.", "danger")
        return redirect(url_for("transaksi.detail", id=id))
    # Ekstensi saja tidak cukup: isi file harus benar-benar gambar
    # dan formatnya harus cocok dengan ekstensinya.
    format_asli = jenis_gambar(isi)
    ekstensi_normal = "jpg" if ekstensi == "jpeg" else ekstensi
    if format_asli is None or format_asli != ekstensi_normal:
        flash("Isi file bukan gambar JPG, PNG, atau WebP yang valid.",
              "danger")
        return redirect(url_for("transaksi.detail", id=id))

    conn = get_connection()
    if conn is None:
        return "Koneksi database gagal!", 500
    cursor = None
    nama_file = None
    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            "SELECT id_servis FROM transaksi_servis WHERE id_servis = %s",
            (id,))
        if cursor.fetchone() is None:
            flash("Transaksi servis tidak ditemukan!", "warning")
            return redirect(url_for("transaksi.index"))
        # Nama acak uuid penuh, disimpan di luar static publik.
        nama_file = f"{uuid.uuid4().hex}.{format_asli}"
        with open(os.path.join(_folder_foto_privat(), nama_file),
                  "wb") as tujuan:
            tujuan.write(isi)
        cursor.execute(
            """INSERT INTO foto_transaksi
                   (id_servis, nama_file, jenis, keterangan)
               VALUES (%s, %s, %s, %s)""",
            (id, nama_file, jenis, keterangan or None))
        conn.commit()
        flash("Foto kondisi unit berhasil diunggah!", "success")
    except Exception as error:
        conn.rollback()
        print(f"Gagal mengunggah foto: {error}")
        if nama_file:
            _hapus_berkas_foto(nama_file)
        flash("Foto gagal diunggah. Periksa koneksi database.", "danger")
    finally:
        if cursor is not None:
            cursor.close()
        conn.close()
    return redirect(url_for("transaksi.detail", id=id))


# MENYAJIKAN FOTO KONDISI UNIT (wajib login + peran, dijaga app.py)
@transaksi_bp.route("/transaksi/detail/<int:id>/foto/<int:id_foto>")
def lihat_foto(id, id_foto):
    conn = get_connection()
    if conn is None:
        return "Koneksi database gagal!", 500
    cursor = None
    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            """SELECT nama_file FROM foto_transaksi
               WHERE id_foto = %s AND id_servis = %s""",
            (id_foto, id))
        baris = cursor.fetchone()
    finally:
        if cursor is not None:
            cursor.close()
        conn.close()
    if baris is None:
        abort(404)
    path = _path_foto(baris["nama_file"])
    if path is None:
        abort(404)
    mimetype = {"jpg": "image/jpeg", "jpeg": "image/jpeg",
                "png": "image/png", "webp": "image/webp"}.get(
                    path.rsplit(".", 1)[-1].lower(),
                    "application/octet-stream")
    respons = send_file(path, mimetype=mimetype)
    respons.headers["Content-Disposition"] = "inline"
    respons.headers["Cache-Control"] = "private, no-store"
    return respons


# MENGHAPUS FOTO KONDISI UNIT
@transaksi_bp.route(
    "/transaksi/detail/<int:id>/foto/<int:id_foto>/hapus",
    methods=["POST"])
def hapus_foto(id, id_foto):
    conn = get_connection()
    if conn is None:
        return "Koneksi database gagal!", 500
    cursor = None
    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            """SELECT nama_file FROM foto_transaksi
               WHERE id_foto = %s AND id_servis = %s""",
            (id_foto, id))
        baris = cursor.fetchone()
        if baris is None:
            flash("Foto tidak ditemukan.", "warning")
        else:
            cursor.execute(
                "DELETE FROM foto_transaksi WHERE id_foto = %s", (id_foto,))
            conn.commit()
            _hapus_berkas_foto(baris["nama_file"])
            flash("Foto berhasil dihapus!", "success")
    except Exception as error:
        conn.rollback()
        print(f"Gagal menghapus foto: {error}")
        flash("Foto gagal dihapus.", "danger")
    finally:
        if cursor is not None:
            cursor.close()
        conn.close()
    return redirect(url_for("transaksi.detail", id=id))
