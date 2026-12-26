from decimal import Decimal
from .base_model import BaseModel, pola_pencarian


class TransaksiServis(BaseModel):
    table = "transaksi_servis"
    primary_key = "id_servis"

    STATUS = (
        "Menunggu", "Diproses", "Menunggu Sparepart",
        "Selesai", "Diambil", "Dibatalkan"
    )

    def semua(self, keyword=""):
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
               ORDER BY ts.id_servis DESC""",
            (pola, pola, pola, pola)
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
        return self._execute(
            """UPDATE transaksi_servis
               SET status_servis=%s, tanggal_selesai=%s
               WHERE id_servis=%s""",
            (status, tanggal_selesai, id_servis)
        )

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
                """SELECT id_sparepart, nama_sparepart, stok, harga_jual
                   FROM sparepart WHERE id_sparepart=%s FOR UPDATE""",
                (id_sparepart,)
            )
            part = cursor.fetchone()
            if part is None:
                raise ValueError("Sparepart tidak ditemukan.")
            if part["stok"] < jumlah:
                raise ValueError(f"Stok tidak cukup. Tersedia: {part['stok']}.")
            harga = Decimal(str(part["harga_jual"] or 0))
            subtotal = harga * jumlah
            cursor.execute(
                """INSERT INTO detail_sparepart
                   (id_servis, id_sparepart, jumlah, harga_satuan, subtotal)
                   VALUES (%s,%s,%s,%s,%s)""",
                (id_servis, id_sparepart, jumlah, harga, subtotal)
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
