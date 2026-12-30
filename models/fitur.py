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
    # Laporan laba/komisi hanya admin. Kasir tetap bisa transaksi,
    # pembayaran, pelanggan, perangkat, nota, dan kasir penjualan,
    # tetapi tidak melihat laba, modal, margin, atau komisi teknisi.
    "laporan": ("admin",),
    # Pola kunci layar hanya admin dan teknisi yang membuka unit.
    # Kasir boleh mencatatnya saat menerima unit, tidak menampilkannya.
    "pola_kunci": ("admin", "teknisi"),
    "pengguna": ("admin",),
    "backup": ("admin",),
    "nota_cetak": ("admin", "kasir"),
    # Kasir penjualan langsung: admin dan kasir, teknisi tidak.
    "kasir": ("admin", "kasir"),
}


def peran_aman(peran):
    """Peran yang benar-benar dipakai untuk keputusan akses.

    Peran kosong atau tidak dikenal (data lama/korup, typo) turun ke
    peran paling terbatas, bukan naik menjadi admin.
    """
    return peran if peran in PERAN else "kasir"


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
        # Tautan berisi token cek nota: jangan diteruskan ke orang
        # lain, pemegang tautan bisa melihat status servis ini.
        baris.append(
            f"Cek status kapan saja lewat tautan pribadi ini: "
            f"{url_cek_nota} Terima kasih!")
    else:
        baris.append(
            f"Cek status kapan saja di halaman Cek Nota dengan nomor nota "
            f"#{nota} dan nomor telepon terdaftar. Terima kasih!")
    return f"https://wa.me/{nomor}?text=" + quote("\n".join(baris))


# --- Fase 1 Batch B: IMEI, tanda tangan, pola kunci, persetujuan ----------

def samarkan(nilai, tampil=4):
    """Samarkan nomor sensitif untuk halaman publik: hanya 4 digit
    terakhir yang terlihat, mis. IMEI 35xxxxxxxxxx1234."""
    teks = re.sub(r"\s+", "", str(nilai or ""))
    if not teks:
        return ""
    if len(teks) <= tampil:
        return "•" * len(teks)
    return "•" * min(len(teks) - tampil, 10) + teks[-tampil:]


MAKS_TANDA_TANGAN = 200 * 1024  # byte PNG hasil decode


def validasi_tanda_tangan(data_uri):
    """Validasi tanda tangan canvas: harus PNG data URI asli.

    Mengembalikan data URI bersih, atau None bila kosong. Melempar
    ValueError bila format/ukuran tidak masuk akal, supaya gambar
    sembarang (atau script) tidak bisa menyusup lewat field ini.
    """
    import base64
    import binascii
    import struct

    teks = (data_uri or "").strip()
    if not teks:
        return None
    awalan = "data:image/png;base64,"
    if not teks.startswith(awalan):
        raise ValueError("Tanda tangan harus berupa gambar PNG dari canvas.")
    muatan = teks[len(awalan):]
    if len(muatan) > (MAKS_TANDA_TANGAN // 3 + 2) * 4:
        raise ValueError("Tanda tangan terlalu besar. Hapus lalu gambar ulang.")
    try:
        mentah = base64.b64decode(muatan, validate=True)
    except (binascii.Error, ValueError):
        raise ValueError("Data tanda tangan tidak valid.")
    if len(mentah) > MAKS_TANDA_TANGAN:
        raise ValueError("Tanda tangan terlalu besar. Hapus lalu gambar ulang.")
    if len(mentah) < 33 or not mentah.startswith(b"\x89PNG\r\n\x1a\n") \
            or mentah[12:16] != b"IHDR":
        raise ValueError("Tanda tangan harus berupa gambar PNG dari canvas.")
    lebar, tinggi = struct.unpack(">II", mentah[16:24])
    if not (10 <= lebar <= 2000 and 10 <= tinggi <= 2000):
        raise ValueError("Ukuran gambar tanda tangan tidak masuk akal.")
    return awalan + muatan


def validasi_pola_kunci(nilai):
    """Pola kunci grid 3x3 sebagai urutan titik 0-8, mis. "0,1,2,5".

    Kosong berarti tidak dicatat. Minimal 4 titik seperti pola kunci
    Android, tiap titik hanya boleh sekali. Hasil validasi ini lalu
    dienkripsi (keamanan.py) sebelum disimpan, dan hanya
    admin/teknisi yang bisa menampilkannya di detail transaksi.
    Tidak pernah tampil di halaman publik, nota, atau struk.
    """
    teks = (nilai or "").strip()
    if not teks:
        return None
    bagian = [b.strip() for b in re.split(r"[,\-\s]+", teks) if b.strip()]
    try:
        titik = [int(b) for b in bagian]
    except ValueError:
        raise ValueError("Pola kunci tidak valid.")
    if len(titik) < 4 or len(titik) > 9:
        raise ValueError("Pola kunci minimal 4 titik.")
    if any(t < 0 or t > 8 for t in titik) or len(set(titik)) != len(titik):
        raise ValueError("Pola kunci tidak valid.")
    return ",".join(str(t) for t in titik)


def hash_token_persetujuan(token):
    """Hash SHA-256 token link persetujuan; token mentah tidak disimpan."""
    import hashlib
    return hashlib.sha256((token or "").encode("utf-8")).hexdigest()


def tautan_wa_persetujuan(transaksi, url_persetujuan, total_estimasi):
    """Pesan WhatsApp berisi link persetujuan estimasi untuk pelanggan."""
    nomor = normalisasi_wa(transaksi.get("no_telepon"))
    if not nomor:
        return None
    nama = transaksi.get("nama_pelanggan") or "Kak"
    perangkat = " ".join(
        str(transaksi.get(k) or "") for k in ("merek", "model")).strip()
    nota = transaksi.get("id_servis")
    baris = [
        f"Halo {nama}, dari FixPoint (manajemen servis HP dan laptop).",
        f"Estimasi biaya servis nota #{nota} ({perangkat}): "
        f"{rupiah(total_estimasi)}.",
        "Rinciannya bisa kamu lihat dan setujui di tautan ini: "
        f"{url_persetujuan}",
        "Pengerjaan kami lanjutkan setelah kamu menyetujui estimasi "
        "tersebut. Terima kasih!",
    ]
    return f"https://wa.me/{nomor}?text=" + quote("\n".join(baris))
