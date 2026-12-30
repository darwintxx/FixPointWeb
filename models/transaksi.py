from decimal import Decimal, ROUND_HALF_UP
from .base_model import BaseModel, pola_pencarian

STATUS_KOMISI = ("Selesai", "Diambil")


def hitung_komisi(biaya_jasa, persen_komisi):
    """Nominal komisi dari biaya jasa, dibulatkan ke sen terdekat."""
    jasa = Decimal(str(biaya_jasa or 0))
    persen = Decimal(str(persen_komisi or 0))
    return (jasa * persen / Decimal("100")).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP)


def snapshot_komisi(cursor, transaksi, status_baru):
    """Kunci persen, nominal, dan teknisi komisi pada transaksi.

    Hanya diisi saat pertama kali masuk Selesai/Diambil dan snapshot
    masih kosong, supaya mengubah persen teknisi, biaya jasa, atau
    teknisi sesudahnya tidak mengubah riwayat komisi. Mengembalikan
    True bila snapshot baru ditulis. Cursor dipakai bersama perubahan
    statusnya agar satu transaksi database.
    """
    if status_baru not in STATUS_KOMISI:
        return False
    if transaksi.get("komisi_persen_snapshot") is not None:
        return False
    cursor.execute(
        "SELECT persen_komisi FROM teknisi WHERE id_teknisi=%s",
        (transaksi["id_teknisi"],),
    )
    baris = cursor.fetchone()
    persen = Decimal(str((baris or {}).get("persen_komisi") or 0))
    nominal = hitung_komisi(transaksi.get("biaya_jasa"), persen)
    cursor.execute(
        """UPDATE transaksi_servis
           SET komisi_persen_snapshot=%s, komisi_nominal_snapshot=%s,
               komisi_teknisi_snapshot=%s
           WHERE id_servis=%s AND komisi_persen_snapshot IS NULL""",
        (persen, nominal, transaksi["id_teknisi"],
         transaksi["id_servis"]),
    )
    return True


class TransaksiServis(BaseModel):
    table = "transaksi_servis"
    primary_key = "id_servis"

    STATUS = (
        "Menunggu", "Diproses", "Menunggu Sparepart",
        "Selesai", "Diambil", "Dibatalkan"
    )

    def semua(self, keyword="", batas=None):
        pola = pola_pencarian(keyword)
        return self._fetch_all(
            """SELECT ts.*, p.jenis_perangkat, p.merek, p.model,
               pl.nama AS nama_pelanggan, t.nama_teknisi
               FROM transaksi_servis ts
               JOIN perangkat p ON ts.id_perangkat=p.id_perangkat
               JOIN pelanggan pl ON p.id_pelanggan=pl.id_pelanggan
               JOIN teknisi t ON ts.id_teknisi=t.id_teknisi
               WHERE pl.nama LIKE %s ESCAPE '!' OR p.merek LIKE %s ESCAPE '!'
               OR p.model LIKE %s ESCAPE '!' OR ts.status_servis LIKE %s ESCAPE '!'
               ORDER BY ts.id_servis DESC LIMIT %s""",
            (pola, pola, pola, pola, batas or 100000)
        )

    def cari(self, id_servis):
        return self._fetch_one(
            "SELECT * FROM transaksi_servis WHERE id_servis=%s",
            (id_servis,)
        )

    def tambah(self, id_perangkat, id_teknisi, keluhan, diagnosa,
               tanggal_masuk, estimasi_selesai, biaya_jasa):
        return self._execute(
            """INSERT INTO transaksi_servis
               (id_perangkat, id_teknisi, keluhan, diagnosa, tanggal_masuk,
                estimasi_selesai, biaya_jasa, status_servis)
               VALUES (%s,%s,%s,%s,%s,%s,%s,'Menunggu')""",
            (id_perangkat, id_teknisi, keluhan, diagnosa,
             tanggal_masuk, estimasi_selesai, biaya_jasa)
        )

    def ubah_status(self, id_servis, status, tanggal_selesai=None):
        if status not in self.STATUS:
            raise ValueError("Status servis tidak valid.")
        conn = __import__("connection").get_connection()
        if conn is None:
            raise ConnectionError("Koneksi database gagal!")
        cursor = None
        try:
            cursor = conn.cursor(dictionary=True)
            cursor.execute(
                "SELECT * FROM transaksi_servis WHERE id_servis=%s",
                (id_servis,),
            )
            transaksi = cursor.fetchone()
            if transaksi is None:
                raise ValueError("Transaksi servis tidak ditemukan.")
            cursor.execute(
                """UPDATE transaksi_servis
                   SET status_servis=%s, tanggal_selesai=%s
                   WHERE id_servis=%s""",
                (status, tanggal_selesai, id_servis),
            )
            snapshot_komisi(cursor, transaksi, status)
            conn.commit()
            return cursor.lastrowid, cursor.rowcount
        except Exception:
            conn.rollback()
            raise
        finally:
            if cursor is not None:
                cursor.close()
            conn.close()

    def tambah_sparepart(self, id_servis, id_sparepart, jumlah):
        if jumlah <= 0:
            raise ValueError("Jumlah harus lebih dari nol.")
        conn = __import__("connection").get_connection()
        if conn is None:
            raise ConnectionError("Koneksi database gagal!")
        cursor = None
        try:
            cursor = conn.cursor(dictionary=True)
            conn.start_transaction()
            cursor.execute(
                "SELECT id_servis FROM transaksi_servis WHERE id_servis=%s FOR UPDATE",
                (id_servis,)
            )
            if cursor.fetchone() is None:
                raise ValueError("Transaksi servis tidak ditemukan.")
            cursor.execute(
                """SELECT id_sparepart, nama_sparepart, stok, harga_beli,
                          harga_jual
                   FROM sparepart WHERE id_sparepart=%s FOR UPDATE""",
                (id_sparepart,)
            )
            part = cursor.fetchone()
            if part is None:
                raise ValueError("Sparepart tidak ditemukan.")
            if part["stok"] < jumlah:
                raise ValueError(f"Stok tidak cukup. Tersedia: {part['stok']}.")
            harga = Decimal(str(part["harga_jual"] or 0))
            # Snapshot harga beli saat dipakai: mengubah harga beli
            # sparepart sesudahnya tidak mengubah modal laporan lama.
            harga_beli = Decimal(str(part.get("harga_beli") or 0))
            subtotal = harga * jumlah
            cursor.execute(
                """INSERT INTO detail_sparepart
                   (id_servis, id_sparepart, jumlah, harga_satuan,
                    harga_beli_satuan, subtotal)
                   VALUES (%s,%s,%s,%s,%s,%s)""",
                (id_servis, id_sparepart, jumlah, harga, harga_beli,
                 subtotal)
            )
            cursor.execute(
                "UPDATE sparepart SET stok=stok-%s WHERE id_sparepart=%s",
                (jumlah, id_sparepart)
            )
            conn.commit()
            return True
        except Exception:
            conn.rollback()
            raise
        finally:
            if cursor is not None:
                cursor.close()
            conn.close()
