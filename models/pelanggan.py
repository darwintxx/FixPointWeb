from .base_model import BaseModel, pola_pencarian


class Pelanggan(BaseModel):
    table = "pelanggan"
    primary_key = "id_pelanggan"

    def semua(self, keyword="", batas=None):
        pola = pola_pencarian(keyword)
        return self._fetch_all(
            """SELECT * FROM pelanggan
               WHERE nama LIKE %s ESCAPE '!' OR no_telepon LIKE %s ESCAPE '!'
               ORDER BY id_pelanggan DESC LIMIT %s""",
            (pola, pola, batas or 100000)
        )

    def cari(self, id_pelanggan):
        return self._fetch_one(
            "SELECT * FROM pelanggan WHERE id_pelanggan=%s",
            (id_pelanggan,)
        )

    def tambah(self, nama, no_telepon, alamat):
        return self._execute(
            "INSERT INTO pelanggan (nama, no_telepon, alamat) VALUES (%s,%s,%s)",
            (nama, no_telepon, alamat)
        )

    def ubah(self, id_pelanggan, nama, no_telepon, alamat):
        return self._execute(
            """UPDATE pelanggan SET nama=%s, no_telepon=%s, alamat=%s
               WHERE id_pelanggan=%s""",
            (nama, no_telepon, alamat, id_pelanggan)
        )

    def hapus(self, id_pelanggan):
        return self._execute(
            "DELETE FROM pelanggan WHERE id_pelanggan=%s",
            (id_pelanggan,)
        )
