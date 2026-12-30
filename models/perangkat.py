from .base_model import BaseModel, pola_pencarian


class Perangkat(BaseModel):
    table = "perangkat"
    primary_key = "id_perangkat"

    def semua(self, keyword="", batas=None):
        pola = pola_pencarian(keyword)
        return self._fetch_all(
            """SELECT p.*, pl.nama AS nama_pelanggan
               FROM perangkat p JOIN pelanggan pl
               ON p.id_pelanggan=pl.id_pelanggan
               WHERE p.merek LIKE %s ESCAPE '!' OR p.model LIKE %s ESCAPE '!' OR pl.nama LIKE %s ESCAPE '!'
               ORDER BY p.id_perangkat DESC LIMIT %s""",
            (pola, pola, pola, batas or 100000)
        )

    def cari(self, id_perangkat):
        return self._fetch_one(
            "SELECT * FROM perangkat WHERE id_perangkat=%s",
            (id_perangkat,)
        )

    def daftar_pelanggan(self):
        return self._fetch_all("SELECT * FROM pelanggan ORDER BY nama ASC")

    def tambah(self, id_pelanggan, jenis, merek, model, nomor_seri,
               kelengkapan, imei=None):
        return self._execute(
            """INSERT INTO perangkat
               (id_pelanggan, jenis_perangkat, merek, model, nomor_seri,
                kelengkapan, imei)
               VALUES (%s,%s,%s,%s,%s,%s,%s)""",
            (id_pelanggan, jenis, merek, model, nomor_seri, kelengkapan,
             imei or None)
        )

    def ubah(self, id_perangkat, id_pelanggan, jenis, merek, model,
             nomor_seri, kelengkapan, imei=None):
        return self._execute(
            """UPDATE perangkat SET id_pelanggan=%s, jenis_perangkat=%s,
               merek=%s, model=%s, nomor_seri=%s, kelengkapan=%s, imei=%s
               WHERE id_perangkat=%s""",
            (id_pelanggan, jenis, merek, model, nomor_seri, kelengkapan,
             imei or None, id_perangkat)
        )

    def hapus(self, id_perangkat):
        return self._execute(
            "DELETE FROM perangkat WHERE id_perangkat=%s",
            (id_perangkat,)
        )
