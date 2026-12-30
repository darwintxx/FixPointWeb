from .base_model import BaseModel, pola_pencarian


class Teknisi(BaseModel):
    table = "teknisi"
    primary_key = "id_teknisi"

    def semua(self, keyword="", batas=None):
        pola = pola_pencarian(keyword)
        return self._fetch_all(
            """SELECT * FROM teknisi
               WHERE nama_teknisi LIKE %s ESCAPE '!' OR keahlian LIKE %s ESCAPE '!'
               ORDER BY id_teknisi DESC LIMIT %s""",
            (pola, pola, batas or 100000)
        )

    def cari(self, id_teknisi):
        return self._fetch_one(
            "SELECT * FROM teknisi WHERE id_teknisi=%s",
            (id_teknisi,)
        )

    def tambah(self, nama, telepon, keahlian, status, persen_komisi=0):
        return self._execute(
            """INSERT INTO teknisi
               (nama_teknisi, no_telepon, keahlian, status, persen_komisi)
               VALUES (%s,%s,%s,%s,%s)""",
            (nama, telepon, keahlian, status, persen_komisi)
        )

    def ubah(self, id_teknisi, nama, telepon, keahlian, status,
             persen_komisi=0):
        return self._execute(
            """UPDATE teknisi SET nama_teknisi=%s, no_telepon=%s,
               keahlian=%s, status=%s, persen_komisi=%s
               WHERE id_teknisi=%s""",
            (nama, telepon, keahlian, status, persen_komisi, id_teknisi)
        )

    def hapus(self, id_teknisi):
        return self._execute(
            "DELETE FROM teknisi WHERE id_teknisi=%s",
            (id_teknisi,)
        )
