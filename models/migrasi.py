"""Migrasi skema otomatis FixPoint v3.3 (Fitur Lengkap).

Pengguna cukup menimpa file patch; tabel dan kolom baru dibuat sendiri
pada request pertama, tanpa menghapus data lama dan tanpa perlu
menjalankan ulang create_database.py.

Kompatibel MySQL (produksi) dan SQLite (harness pengujian): dialek
dideteksi dari keberhasilan query information_schema.
"""
from connection import get_connection

_sudah_jalan = False


def _dialek_mysql(cursor):
    try:
        cursor.execute(
            "SELECT COUNT(*) AS jumlah FROM information_schema.tables "
            "WHERE table_schema = DATABASE()"
        )
        cursor.fetchone()
        return True
    except Exception:
        return False


def _kolom_ada(cursor, mysql, tabel, kolom):
    if mysql:
        cursor.execute(
            """SELECT COUNT(*) AS jumlah FROM information_schema.columns
               WHERE table_schema = DATABASE()
                 AND table_name = %s AND column_name = %s""",
            (tabel, kolom),
        )
        baris = cursor.fetchone()
        return bool(baris and baris["jumlah"])
    cursor.execute(f"PRAGMA table_info({tabel})")
    return any(b["name"] == kolom for b in cursor.fetchall())


def _tabel_ada(cursor, mysql, tabel):
    if mysql:
        cursor.execute(
            """SELECT COUNT(*) AS jumlah FROM information_schema.tables
               WHERE table_schema = DATABASE() AND table_name = %s""",
            (tabel,),
        )
        baris = cursor.fetchone()
        return bool(baris and baris["jumlah"])
    cursor.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name=%s",
        (tabel,),
    )
    return cursor.fetchone() is not None


def pastikan_skema():
    """Buat tabel/kolom fitur v3.3 bila belum ada. Aman dipanggil berulang."""
    global _sudah_jalan
    if _sudah_jalan:
        return True
    conn = get_connection()
    if conn is None:
        return False
    cursor = None
    try:
        cursor = conn.cursor(dictionary=True)
        mysql = _dialek_mysql(cursor)
        pk = "INT AUTO_INCREMENT PRIMARY KEY" if mysql \
            else "INTEGER PRIMARY KEY AUTOINCREMENT"
        engine = " ENGINE=InnoDB" if mysql else ""

        tabel_baru = [
            f"""CREATE TABLE IF NOT EXISTS pengguna (
                id_pengguna {pk},
                username VARCHAR(50) NOT NULL UNIQUE,
                nama VARCHAR(100),
                password_hash VARCHAR(255) NOT NULL,
                peran VARCHAR(20) NOT NULL DEFAULT 'admin',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            ){engine}""",
            f"""CREATE TABLE IF NOT EXISTS pembayaran (
                id_pembayaran {pk},
                id_servis INT NOT NULL,
                jumlah DECIMAL(12,2) NOT NULL,
                metode VARCHAR(20) NOT NULL DEFAULT 'Tunai',
                keterangan VARCHAR(255),
                tanggal TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                dibuat_oleh VARCHAR(50),
                CONSTRAINT fk_pembayaran_transaksi FOREIGN KEY (id_servis)
                    REFERENCES transaksi_servis(id_servis)
                    ON UPDATE CASCADE ON DELETE CASCADE
            ){engine}""",
            f"""CREATE TABLE IF NOT EXISTS riwayat_status (
                id_riwayat {pk},
                id_servis INT NOT NULL,
                status_lama VARCHAR(30),
                status_baru VARCHAR(30) NOT NULL,
                catatan VARCHAR(255),
                diubah_oleh VARCHAR(50),
                waktu TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                CONSTRAINT fk_riwayat_transaksi FOREIGN KEY (id_servis)
                    REFERENCES transaksi_servis(id_servis)
                    ON UPDATE CASCADE ON DELETE CASCADE
            ){engine}""",
            f"""CREATE TABLE IF NOT EXISTS riwayat_stok (
                id_riwayat_stok {pk},
                id_sparepart INT NOT NULL,
                perubahan INT NOT NULL,
                stok_sesudah INT NOT NULL,
                keterangan VARCHAR(255),
                oleh VARCHAR(50),
                waktu TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                CONSTRAINT fk_riwayat_stok_sparepart FOREIGN KEY (id_sparepart)
                    REFERENCES sparepart(id_sparepart)
                    ON UPDATE CASCADE ON DELETE CASCADE
            ){engine}""",
            f"""CREATE TABLE IF NOT EXISTS foto_transaksi (
                id_foto {pk},
                id_servis INT NOT NULL,
                nama_file VARCHAR(255) NOT NULL,
                jenis VARCHAR(20) NOT NULL DEFAULT 'diterima',
                keterangan VARCHAR(255),
                waktu TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                CONSTRAINT fk_foto_transaksi FOREIGN KEY (id_servis)
                    REFERENCES transaksi_servis(id_servis)
                    ON UPDATE CASCADE ON DELETE CASCADE
            ){engine}""",
        ]
        # Tabel ber-FK hanya dibuat bila tabel induknya sudah ada
        # (database baru dibuat lewat create_database.py).
        ada_transaksi = _tabel_ada(cursor, mysql, "transaksi_servis")
        ada_sparepart = _tabel_ada(cursor, mysql, "sparepart")
        for i, ddl in enumerate(tabel_baru):
            if i in (1, 2, 4) and not ada_transaksi:
                continue
            if i == 3 and not ada_sparepart:
                continue
            cursor.execute(ddl)

        # Kolom baru pada tabel lama (hanya bila tabelnya sudah ada).
        kolom_baru = [
            ("pengguna", "peran",
             "VARCHAR(20) NOT NULL DEFAULT 'admin'"),
            ("transaksi_servis", "garansi_hari",
             "INT NOT NULL DEFAULT 30"),
            ("sparepart", "stok_minimum",
             "INT NOT NULL DEFAULT 5"),
        ]
        for tabel, kolom, definisi in kolom_baru:
            if _tabel_ada(cursor, mysql, tabel) and \
                    not _kolom_ada(cursor, mysql, tabel, kolom):
                cursor.execute(
                    f"ALTER TABLE {tabel} ADD COLUMN {kolom} {definisi}"
                )

        conn.commit()
        _sudah_jalan = True
        return True
    except Exception as error:
        print(f"Migrasi skema v3.3 gagal (akan dicoba lagi): {error}")
        try:
            conn.rollback()
        except Exception:
            pass
        return False
    finally:
        if cursor is not None:
            cursor.close()
        conn.close()
