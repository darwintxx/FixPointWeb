from connection import get_connection


def pola_pencarian(keyword):
    """Pola LIKE yang aman: % dan _ dari pengguna dianggap teks biasa,
    bukan wildcard. Dipakai bersama klausa ESCAPE '!' di query."""
    aman = (keyword or "").replace("!", "!!").replace("%", "!%").replace("_", "!_")
    return f"%{aman}%"


class BaseModel:
    """Class dasar untuk akses database dengan pengelolaan koneksi terpusat."""

    table = None
    primary_key = None

    def jumlah(self):
        """COUNT(*) tanpa memuat seluruh baris (untuk dashboard)."""
        baris = self._fetch_one(
            f"SELECT COUNT(*) AS jumlah FROM {self.table}")
        return baris["jumlah"] if baris else 0

    def _fetch_all(self, sql, params=()):
        conn = get_connection()
        if conn is None:
            raise ConnectionError("Koneksi database gagal!")
        cursor = None
        try:
            cursor = conn.cursor(dictionary=True)
            cursor.execute(sql, params)
            return cursor.fetchall()
        finally:
            if cursor is not None:
                cursor.close()
            conn.close()

    def _fetch_one(self, sql, params=()):
        conn = get_connection()
        if conn is None:
            raise ConnectionError("Koneksi database gagal!")
        cursor = None
        try:
            cursor = conn.cursor(dictionary=True)
            cursor.execute(sql, params)
            return cursor.fetchone()
        finally:
            if cursor is not None:
                cursor.close()
            conn.close()

    def _execute(self, sql, params=()):
        conn = get_connection()
        if conn is None:
            raise ConnectionError("Koneksi database gagal!")
        cursor = None
        try:
            cursor = conn.cursor()
            cursor.execute(sql, params)
            conn.commit()
            return cursor.lastrowid, cursor.rowcount
        except Exception:
            conn.rollback()
            raise
        finally:
            if cursor is not None:
                cursor.close()
            conn.close()
