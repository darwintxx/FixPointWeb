from werkzeug.security import check_password_hash, generate_password_hash

from connection import get_connection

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
                sesi_versi INT NOT NULL DEFAULT 1,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )"""
        )
        # Tabel lama belum punya sesi_versi (penanda pencabutan sesi
        # saat password direset). ALTER gagal bila kolom sudah ada;
        # itu bukan error.
        try:
            self._execute(
                "ALTER TABLE pengguna ADD COLUMN "
                "sesi_versi INT NOT NULL DEFAULT 1")
        except Exception:
            pass
        # Sentinel setup: baris tunggal yang dikunci saat admin
        # pertama dibuat, supaya dua request setup bersamaan tidak
        # sama-sama lolos (lihat buat_admin_pertama).
        self._execute(
            """CREATE TABLE IF NOT EXISTS kunci_setup (
                id INT PRIMARY KEY
            )""")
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
        if peran not in ("admin", "teknisi", "kasir"):
            # Peran tidak dikenal tidak boleh diam-diam jadi admin.
            raise ValueError("Peran tidak valid.")
        self._pastikan_tabel()
        return self._execute(
            """INSERT INTO pengguna (username, nama, password_hash, peran)
               VALUES (%s, %s, %s, %s)""",
            (username, nama, generate_password_hash(password), peran),
        )

    def buat_admin_pertama(self, username, nama, password):
        """Buat admin pertama secara atomik. False bila sudah ada akun.

        Baris sentinel kunci_setup disisipkan dalam transaksi yang
        sama: request setup kedua yang bersamaan akan gagal di kunci
        unik sentinel (atau melihat pengguna sudah ada), jadi tidak
        ada dua admin pertama. Sentinel yang ter-commit menutup setup
        untuk selamanya.
        """
        self._pastikan_tabel()
        conn = get_connection()
        if conn is None:
            raise ConnectionError("Koneksi database gagal!")
        cursor = None
        try:
            cursor = conn.cursor()
            conn.start_transaction()
            try:
                cursor.execute("INSERT INTO kunci_setup (id) VALUES (1)")
            except Exception:
                conn.rollback()
                return False
            cursor.execute("SELECT COUNT(*) FROM pengguna")
            if cursor.fetchone()[0]:
                conn.rollback()
                return False
            cursor.execute(
                """INSERT INTO pengguna
                       (username, nama, password_hash, peran)
                   VALUES (%s, %s, %s, 'admin')""",
                (username, nama, generate_password_hash(password)),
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

    def ubah_peran(self, username, peran):
        self._pastikan_tabel()
        # sesi_versi naik: sesi lama akun itu dicabut, harus login
        # ulang dengan peran barunya.
        return self._execute(
            "UPDATE pengguna SET peran = %s, "
            "sesi_versi = sesi_versi + 1 WHERE username = %s",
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
        # sesi_versi naik: semua sesi lama akun itu (termasuk cookie
        # yang mungkin dicuri) dicabut di request berikutnya.
        return self._execute(
            "UPDATE pengguna SET password_hash = %s, "
            "sesi_versi = sesi_versi + 1 WHERE username = %s",
            (generate_password_hash(password_baru), username),
        )

    def hapus(self, username):
        self._pastikan_tabel()
        return self._execute(
            "DELETE FROM pengguna WHERE username = %s", (username,)
        )
