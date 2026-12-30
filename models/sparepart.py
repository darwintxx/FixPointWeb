from .base_model import BaseModel, pola_pencarian


class Sparepart(BaseModel):
    table = "sparepart"
    primary_key = "id_sparepart"

    def semua(self, keyword="", batas=None):
        pola = pola_pencarian(keyword)
        return self._fetch_all(
            """SELECT * FROM sparepart
               WHERE nama_sparepart LIKE %s ESCAPE '!' OR kategori LIKE %s ESCAPE '!'
               ORDER BY id_sparepart DESC LIMIT %s""",
            (pola, pola, batas or 100000)
        )

    def cari(self, id_sparepart):
        return self._fetch_one(
            "SELECT * FROM sparepart WHERE id_sparepart=%s",
            (id_sparepart,)
        )

    def ringkasan_stok(self):
        return self._fetch_one(
            """SELECT COUNT(*) AS total_item,
               COALESCE(SUM(stok),0) AS total_stok,
               SUM(CASE WHEN stok <= stok_minimum THEN 1 ELSE 0 END)
               AS stok_menipis FROM sparepart"""
        )

    def menipis(self):
        """Sparepart yang stoknya sudah menyentuh/di bawah minimum."""
        return self._fetch_all(
            """SELECT * FROM sparepart WHERE stok <= stok_minimum
               ORDER BY stok ASC, nama_sparepart ASC"""
        )

    def riwayat_terbaru(self, batas=10):
        return self._fetch_all(
            """SELECT r.*, s.nama_sparepart FROM riwayat_stok r
               JOIN sparepart s ON s.id_sparepart = r.id_sparepart
               ORDER BY r.id_riwayat_stok DESC LIMIT %s""",
            (batas,)
        )

    def tambah(self, nama, kategori, stok, stok_minimum, harga_beli, harga_jual, satuan):
        return self._execute(
            """INSERT INTO sparepart
               (nama_sparepart, kategori, stok, stok_minimum, harga_beli, harga_jual, satuan)
               VALUES (%s,%s,%s,%s,%s,%s,%s)""",
            (nama, kategori, stok, stok_minimum, harga_beli, harga_jual, satuan)
        )

    def ubah(self, id_sparepart, nama, kategori, stok, stok_minimum, harga_beli, harga_jual, satuan):
        return self._execute(
            """UPDATE sparepart SET nama_sparepart=%s, kategori=%s, stok=%s,
               stok_minimum=%s, harga_beli=%s, harga_jual=%s, satuan=%s
               WHERE id_sparepart=%s""",
            (nama, kategori, stok, stok_minimum, harga_beli, harga_jual, satuan, id_sparepart)
        )

    def hapus(self, id_sparepart):
        return self._execute(
            "DELETE FROM sparepart WHERE id_sparepart=%s",
            (id_sparepart,)
        )
