"""Helper fitur v3.3: pembayaran, garansi, WhatsApp, riwayat, peran.

Fungsi catat_* menerima cursor yang sudah terbuka supaya pencatatan
riwayat ikut satu transaksi database dengan perubahan utamanya.
"""
import re
from datetime import date, datetime, timedelta
from decimal import Decimal
from urllib.parse import quote

from connection import get_connection

METODE_BAYAR = ("Tunai", "Transfer", "QRIS", "Lainnya")
PERAN = ("admin", "teknisi", "kasir")

# Matriks hak akses: area -> peran yang boleh membuka.
# admin selalu boleh semua (ditangani di boleh()).
HAK_AKSES = {
    "dashboard": ("admin", "teknisi", "kasir"),
    "cari": ("admin", "teknisi", "kasir"),
    "transaksi_lihat": ("admin", "teknisi", "kasir"),
    "transaksi_kelola": ("admin", "kasir"),
    "status": ("admin", "teknisi", "kasir"),
    "foto": ("admin", "teknisi", "kasir"),
    "pembayaran": ("admin", "kasir"),
    "pelanggan": ("admin", "kasir"),
    "perangkat": ("admin", "kasir"),
    "teknisi": ("admin",),
    "sparepart": ("admin",),
    "laporan": ("admin", "kasir"),
    "pengguna": ("admin",),
    "backup": ("admin",),
    "nota_cetak": ("admin", "kasir"),
}


def boleh(peran, area):
    if peran == "admin":
        return True
    return peran in HAK_AKSES.get(area, ("admin",))


def rupiah(nilai):
    return "Rp " + f"{float(nilai or 0):,.0f}".replace(",", ".")


# --- Pembayaran -----------------------------------------------------------

def ringkasan_bayar(total_biaya, total_dibayar):
    total = Decimal(str(total_biaya or 0))
    dibayar = Decimal(str(total_dibayar or 0))
    sisa = total - dibayar
    if sisa < 0:
        sisa = Decimal("0")
    if dibayar <= 0:
        status = "Belum Bayar"
    elif sisa <= 0:
        status = "Lunas"
    else:
        status = "Belum Lunas"
    return {"total": total, "dibayar": dibayar, "sisa": sisa,
            "status_bayar": status}


def daftar_pembayaran(cursor, id_servis):
    cursor.execute(
        """SELECT * FROM pembayaran WHERE id_servis = %s
           ORDER BY id_pembayaran ASC""",
        (id_servis,),
    )
    return cursor.fetchall()


def total_dibayar(cursor, id_servis):
    cursor.execute(
        """SELECT COALESCE(SUM(jumlah), 0) AS total FROM pembayaran
           WHERE id_servis = %s""",
        (id_servis,),
    )
    baris = cursor.fetchone()
    return Decimal(str(baris["total"] or 0)) if baris else Decimal("0")


def total_tagihan(cursor, transaksi):
    cursor.execute(
        """SELECT COALESCE(SUM(subtotal), 0) AS total
           FROM detail_sparepart WHERE id_servis = %s""",
        (transaksi["id_servis"],),
    )
    baris = cursor.fetchone()
    total_sparepart = Decimal(str(baris["total"] or 0)) if baris else Decimal("0")
    return Decimal(str(transaksi.get("biaya_jasa") or 0)) + total_sparepart


# --- Riwayat --------------------------------------------------------------

def catat_riwayat_status(cursor, id_servis, status_lama, status_baru,
                         catatan, oleh):
    cursor.execute(
        """INSERT INTO riwayat_status
               (id_servis, status_lama, status_baru, catatan, diubah_oleh)
           VALUES (%s, %s, %s, %s, %s)""",
        (id_servis, status_lama, status_baru, catatan or None, oleh),
    )


def catat_riwayat_stok(cursor, id_sparepart, perubahan, stok_sesudah,
                       keterangan, oleh):
    cursor.execute(
        """INSERT INTO riwayat_stok
               (id_sparepart, perubahan, stok_sesudah, keterangan, oleh)
           VALUES (%s, %s, %s, %s, %s)""",
        (id_sparepart, perubahan, stok_sesudah, keterangan, oleh),
    )


def catat_riwayat_stok_baru(id_sparepart, perubahan, stok_sesudah,
                            keterangan, oleh):
    """Versi koneksi sendiri, untuk route yang memakai model."""
    conn = get_connection()
    if conn is None:
        return
    cursor = None
    try:
        cursor = conn.cursor()
        catat_riwayat_stok(cursor, id_sparepart, perubahan, stok_sesudah,
                           keterangan, oleh)
        conn.commit()
    except Exception as error:
        print(f"Gagal mencatat riwayat stok: {error}")
        conn.rollback()
    finally:
        if cursor is not None:
            cursor.close()
        conn.close()


# --- Garansi --------------------------------------------------------------

def _ke_tanggal(nilai):
    if nilai is None:
        return None
    if isinstance(nilai, datetime):
        return nilai.date()
    if isinstance(nilai, date):
        return nilai
    try:
        return date.fromisoformat(str(nilai)[:10])
    except ValueError:
        return None


def info_garansi(transaksi):
    """Hitung masa garansi dari tanggal selesai servis."""
    try:
        hari = int(transaksi.get("garansi_hari") or 0)
    except (TypeError, ValueError):
        hari = 0
    if hari <= 0:
        return {"hari": 0, "berakhir": None, "label": "Tanpa garansi",
                "aktif": False}
    selesai = _ke_tanggal(transaksi.get("tanggal_selesai"))
    if selesai is None:
        return {"hari": hari, "berakhir": None,
                "label": f"Garansi {hari} hari sejak servis selesai",
                "aktif": False}
    berakhir = selesai + timedelta(days=hari)
    aktif = date.today() <= berakhir
    label = (f"Masih garansi s.d. {berakhir.isoformat()}" if aktif
             else f"Garansi berakhir {berakhir.isoformat()}")
    return {"hari": hari, "berakhir": berakhir, "label": label,
            "aktif": aktif}


# --- WhatsApp -------------------------------------------------------------

def normalisasi_wa(no_telepon):
    """08xx / 8xx / +62xx -> 62xx untuk tautan wa.me."""
    angka = re.sub(r"\D", "", no_telepon or "")
    if angka.startswith("0"):
        angka = "62" + angka[1:]
    elif angka.startswith("8"):
        angka = "62" + angka
    return angka


def tautan_wa(transaksi, total_biaya=None, sisa=None, url_cek_nota=None):
    nomor = normalisasi_wa(transaksi.get("no_telepon"))
    if not nomor:
        return None
    nama = transaksi.get("nama_pelanggan") or "Kak"
    perangkat = " ".join(
        str(transaksi.get(k) or "") for k in ("merek", "model")).strip()
    nota = transaksi.get("id_servis")
    status = transaksi.get("status_servis") or "Menunggu"
    pembuka = {
        "Menunggu": "unit kamu sudah kami terima dan masuk antrean servis",
        "Diproses": "unit kamu sedang dikerjakan teknisi kami",
        "Menunggu Sparepart": "pengerjaan unit kamu menunggu sparepart datang",
        "Selesai": "servis unit kamu sudah selesai dan siap diambil",
        "Diambil": "unit kamu sudah diambil, terima kasih sudah servis di FixPoint",
        "Dibatalkan": "servis unit kamu kami batalkan, silakan hubungi kami untuk info lanjut",
    }.get(status, f"status servis unit kamu sekarang: {status}")
    baris = [
        f"Halo {nama}, dari FixPoint (manajemen servis HP dan laptop).",
        f"Nota #{nota} — {perangkat}: {pembuka}.",
    ]
    if total_biaya is not None:
        baris.append(f"Total biaya: {rupiah(total_biaya)}.")
    if sisa is not None and Decimal(str(sisa)) > 0:
        baris.append(f"Sisa pembayaran: {rupiah(sisa)}.")
    if url_cek_nota:
        baris.append(
            f"Cek status kapan saja di {url_cek_nota} dengan nomor nota "
            f"#{nota} dan nomor telepon terdaftar. Terima kasih!")
    else:
        baris.append(
            f"Cek status kapan saja di halaman Cek Nota dengan nomor nota "
            f"#{nota} dan nomor telepon terdaftar. Terima kasih!")
    return f"https://wa.me/{nomor}?text=" + quote("\n".join(baris))
