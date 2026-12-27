from werkzeug.security import check_password_hash, generate_password_hash

from .base_model import BaseModel


class Pengguna(BaseModel):
    """Akun yang boleh masuk ke aplikasi (admin/teknisi/kasir)."""

    table = "pengguna"
    primary_key = "id_pengguna"

    _tabel_siap = False

    def _pastikan_tabel(self):
        # Tabel dibuat otomatis pada pemakaian pertama, jadi patch ini
        # tidak mengharuskan menjalankan ulang create_database.py.
        if Pengguna._tabel_siap:
            return
        self._execute(
            """CREATE TABLE IF NOT EXISTS pengguna (
                id_pengguna INT AUTO_INCREMENT PRIMARY KEY,
                username VARCHAR(50) NOT NULL UNIQUE,
                nama VARCHAR(100),
                password_hash VARCHAR(255) NOT NULL,
                peran VARCHAR(20) NOT NULL DEFAULT 'admin',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )"""
        )
        Pengguna._tabel_siap = True

    def ada_pengguna(self):
        self._pastikan_tabel()
        baris = self._fetch_one("SELECT COUNT(*) AS jumlah FROM pengguna")
        return bool(baris and baris["jumlah"])

    def cari_username(self, username):
        self._pastikan_tabel()
        return self._fetch_one(
            "SELECT * FROM pengguna WHERE username = %s", (username,)
        )

    def buat_admin(self, username, nama, password, peran="admin"):
        self._pastikan_tabel()
        if peran not in ("admin", "teknisi", "kasir"):
            peran = "admin"
        return self._execute(
            """INSERT INTO pengguna (username, nama, password_hash, peran)
               VALUES (%s, %s, %s, %s)""",
            (username, nama, generate_password_hash(password), peran),
        )

    def ubah_peran(self, username, peran):
        self._pastikan_tabel()
        return self._execute(
            "UPDATE pengguna SET peran = %s WHERE username = %s",
            (peran, username),
        )

    def jumlah_admin(self):
        self._pastikan_tabel()
        baris = self._fetch_one(
            "SELECT COUNT(*) AS jumlah FROM pengguna WHERE peran = 'admin'")
        return baris["jumlah"] if baris else 0

    # Hash dummy supaya waktu respons username tidak ada mirip
    # dengan password salah (tidak membocorkan username terdaftar).
    _hash_dummy = generate_password_hash("fixpoint-dummy-bukan-password")

    def verifikasi(self, username, password):
        pengguna = self.cari_username(username)
        hash_tujuan = pengguna["password_hash"] if pengguna \
            else Pengguna._hash_dummy
        cocok = check_password_hash(hash_tujuan, password)
        if pengguna and cocok:
            return pengguna
        return None

    def semua(self):
        self._pastikan_tabel()
        return self._fetch_all(
            """SELECT id_pengguna, username, nama, peran, created_at
               FROM pengguna ORDER BY id_pengguna ASC"""
        )

    def jumlah(self):
        self._pastikan_tabel()
        baris = self._fetch_one("SELECT COUNT(*) AS jumlah FROM pengguna")
        return baris["jumlah"] if baris else 0

    def reset_password(self, username, password_baru):
        self._pastikan_tabel()
        return self._execute(
            "UPDATE pengguna SET password_hash = %s WHERE username = %s",
            (generate_password_hash(password_baru), username),
        )

    def hapus(self, username):
        self._pastikan_tabel()
        return self._execute(
            "DELETE FROM pengguna WHERE username = %s", (username,)
        )
