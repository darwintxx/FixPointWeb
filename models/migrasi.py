"""Migrasi skema otomatis FixPoint v3.3 (Fitur Lengkap).

Pengguna cukup menimpa file patch; tabel dan kolom baru dibuat sendiri
pada request pertama, tanpa menghapus data lama dan tanpa perlu
menjalankan ulang create_database.py.

Kompatibel MySQL (produksi) dan SQLite (harness pengujian): dialek
dideteksi dari keberhasilan query information_schema.
"""
from connection import get_connection
from keamanan import AWALAN_POLAKUNCI, enkripsi_pola_kunci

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

        # Tabel inti: dibuat otomatis juga supaya deploy baru (mis. Railway)
        # langsung jalan tanpa menjalankan create_database.py manual.
        if mysql:
            for ddl in [
                """CREATE TABLE IF NOT EXISTS pelanggan (
                    id_pelanggan INT AUTO_INCREMENT PRIMARY KEY,
                    nama VARCHAR(100) NOT NULL,
                    no_telepon VARCHAR(20) NOT NULL,
                    alamat TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                ) ENGINE=InnoDB""",
                """CREATE TABLE IF NOT EXISTS perangkat (
                    id_perangkat INT AUTO_INCREMENT PRIMARY KEY,
                    id_pelanggan INT NOT NULL,
                    jenis_perangkat ENUM('HP','Laptop') NOT NULL DEFAULT 'HP',
                    merek VARCHAR(50) NOT NULL,
                    model VARCHAR(100) NOT NULL,
                    nomor_seri VARCHAR(100),
                    kelengkapan TEXT,
                    CONSTRAINT fk_perangkat_pelanggan FOREIGN KEY (id_pelanggan)
                        REFERENCES pelanggan(id_pelanggan)
                        ON UPDATE CASCADE ON DELETE RESTRICT
                ) ENGINE=InnoDB""",
                """CREATE TABLE IF NOT EXISTS teknisi (
                    id_teknisi INT AUTO_INCREMENT PRIMARY KEY,
                    nama_teknisi VARCHAR(100) NOT NULL,
                    no_telepon VARCHAR(20),
                    keahlian VARCHAR(100),
                    status ENUM('Aktif','Tidak Aktif') DEFAULT 'Aktif',
                    persen_komisi DECIMAL(5,2) NOT NULL DEFAULT 0
                ) ENGINE=InnoDB""",
                """CREATE TABLE IF NOT EXISTS transaksi_servis (
                    id_servis INT AUTO_INCREMENT PRIMARY KEY,
                    id_perangkat INT NOT NULL,
                    id_teknisi INT NOT NULL,
                    keluhan TEXT NOT NULL,
                    diagnosa TEXT,
                    tanggal_masuk DATE NOT NULL,
                    estimasi_selesai DATE NULL,
                    tanggal_selesai DATE NULL,
                    biaya_jasa DECIMAL(12,2) DEFAULT 0,
                    garansi_hari INT NOT NULL DEFAULT 30,
                    status_servis ENUM('Menunggu','Diproses','Menunggu Sparepart',
                        'Selesai','Diambil','Dibatalkan') DEFAULT 'Menunggu',
                    komisi_persen_snapshot DECIMAL(5,2) NULL DEFAULT NULL,
                    komisi_nominal_snapshot DECIMAL(12,2) NULL DEFAULT NULL,
                    komisi_teknisi_snapshot INT NULL DEFAULT NULL,
                    CONSTRAINT fk_transaksi_perangkat FOREIGN KEY (id_perangkat)
                        REFERENCES perangkat(id_perangkat)
                        ON UPDATE CASCADE ON DELETE RESTRICT,
                    CONSTRAINT fk_transaksi_teknisi FOREIGN KEY (id_teknisi)
                        REFERENCES teknisi(id_teknisi)
                        ON UPDATE CASCADE ON DELETE RESTRICT
                ) ENGINE=InnoDB""",
                """CREATE TABLE IF NOT EXISTS sparepart (
                    id_sparepart INT AUTO_INCREMENT PRIMARY KEY,
                    nama_sparepart VARCHAR(100) NOT NULL,
                    kategori VARCHAR(50),
                    stok INT NOT NULL DEFAULT 0,
                    stok_minimum INT NOT NULL DEFAULT 5,
                    harga_beli DECIMAL(12,2) NOT NULL DEFAULT 0,
                    harga_jual DECIMAL(12,2) NOT NULL DEFAULT 0,
                    satuan VARCHAR(20) DEFAULT 'Pcs'
                ) ENGINE=InnoDB""",
                """CREATE TABLE IF NOT EXISTS detail_sparepart (
                    id_detail INT AUTO_INCREMENT PRIMARY KEY,
                    id_servis INT NOT NULL,
                    id_sparepart INT NOT NULL,
                    jumlah INT NOT NULL,
                    harga_satuan DECIMAL(12,2) NOT NULL,
                    harga_beli_satuan DECIMAL(12,2) NULL DEFAULT NULL,
                    subtotal DECIMAL(12,2) NOT NULL,
                    CONSTRAINT fk_detail_transaksi FOREIGN KEY (id_servis)
                        REFERENCES transaksi_servis(id_servis)
                        ON UPDATE CASCADE ON DELETE CASCADE,
                    CONSTRAINT fk_detail_sparepart FOREIGN KEY (id_sparepart)
                        REFERENCES sparepart(id_sparepart)
                        ON UPDATE CASCADE ON DELETE RESTRICT
                ) ENGINE=InnoDB""",
            ]:
                cursor.execute(ddl)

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
            # Fase 1 Batch B: kasir penjualan langsung. Snapshot nama
            # dan harga per item supaya riwayat tidak berubah saat
            # sparepart diedit/dihapus (id_sparepart boleh kosong).
            f"""CREATE TABLE IF NOT EXISTS penjualan (
                id_penjualan {pk},
                nama_pembeli VARCHAR(100) NULL DEFAULT NULL,
                total DECIMAL(12,2) NOT NULL DEFAULT 0,
                bayar DECIMAL(12,2) NOT NULL DEFAULT 0,
                kembalian DECIMAL(12,2) NOT NULL DEFAULT 0,
                metode VARCHAR(20) NOT NULL DEFAULT 'Tunai',
                dibuat_oleh VARCHAR(50),
                waktu TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            ){engine}""",
            f"""CREATE TABLE IF NOT EXISTS detail_penjualan (
                id_detail_penjualan {pk},
                id_penjualan INT NOT NULL,
                id_sparepart INT NULL DEFAULT NULL,
                nama_sparepart VARCHAR(100) NOT NULL,
                satuan VARCHAR(20),
                jumlah INT NOT NULL,
                harga_jual_satuan DECIMAL(12,2) NOT NULL DEFAULT 0,
                harga_beli_satuan DECIMAL(12,2) NOT NULL DEFAULT 0,
                subtotal DECIMAL(12,2) NOT NULL DEFAULT 0,
                CONSTRAINT fk_detail_penjualan_penjualan
                    FOREIGN KEY (id_penjualan)
                    REFERENCES penjualan(id_penjualan)
                    ON UPDATE CASCADE ON DELETE CASCADE,
                CONSTRAINT fk_detail_penjualan_sparepart
                    FOREIGN KEY (id_sparepart)
                    REFERENCES sparepart(id_sparepart)
                    ON UPDATE CASCADE ON DELETE SET NULL
            ){engine}""",
            # Fase 1 Batch B: persetujuan estimasi lewat link publik.
            # Yang disimpan hanya hash SHA-256 token, bukan token
            # mentah. Nominal dan rincian adalah snapshot saat link
            # dibuat, jadi yang disetujui pelanggan jelas angkanya
            # walau estimasi di aplikasi berubah sesudahnya.
            f"""CREATE TABLE IF NOT EXISTS persetujuan_estimasi (
                id_persetujuan {pk},
                id_servis INT NOT NULL,
                token_hash CHAR(64) NOT NULL,
                token_aktif INT NOT NULL DEFAULT 1,
                status VARCHAR(20) NOT NULL DEFAULT 'menunggu',
                estimasi_jasa DECIMAL(12,2) NOT NULL DEFAULT 0,
                estimasi_sparepart DECIMAL(12,2) NOT NULL DEFAULT 0,
                estimasi_total DECIMAL(12,2) NOT NULL DEFAULT 0,
                rincian_snapshot TEXT,
                catatan_pelanggan VARCHAR(255),
                dibuat_oleh VARCHAR(50),
                dibuat_pada TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                kedaluwarsa_pada DATETIME NULL DEFAULT NULL,
                dijawab_pada DATETIME NULL DEFAULT NULL,
                CONSTRAINT fk_persetujuan_transaksi FOREIGN KEY (id_servis)
                    REFERENCES transaksi_servis(id_servis)
                    ON UPDATE CASCADE ON DELETE CASCADE
            ){engine}""",
            # Keamanan: catatan kegagalan login/cek nota untuk rate
            # limit. kunci_hash adalah hash IP+identitas, bukan data
            # mentah. Tanpa FK supaya selalu bisa dibuat.
            f"""CREATE TABLE IF NOT EXISTS percobaan_akses (
                id_percobaan {pk},
                jenis VARCHAR(32) NOT NULL,
                kunci_hash CHAR(64) NOT NULL,
                waktu DATETIME NOT NULL
            ){engine}""",
        ]
        # Tabel ber-FK hanya dibuat bila tabel induknya sudah ada
        # (database baru dibuat lewat create_database.py).
        ada_transaksi = _tabel_ada(cursor, mysql, "transaksi_servis")
        ada_sparepart = _tabel_ada(cursor, mysql, "sparepart")
        for i, ddl in enumerate(tabel_baru):
            if i in (1, 2, 4, 7) and not ada_transaksi:
                continue
            if i in (3, 6) and not ada_sparepart:
                continue
            cursor.execute(ddl)

        # Kolom baru pada tabel lama (hanya bila tabelnya sudah ada).
        kolom_baru = [
            ("pengguna", "peran",
             "VARCHAR(20) NOT NULL DEFAULT 'admin'"),
            # Naik tiap reset password/ganti peran: sesi lama dicabut.
            ("pengguna", "sesi_versi",
             "INT NOT NULL DEFAULT 1"),
            ("transaksi_servis", "garansi_hari",
             "INT NOT NULL DEFAULT 30"),
            ("sparepart", "stok_minimum",
             "INT NOT NULL DEFAULT 5"),
            # Fase 1 Batch A: snapshot harga beli saat sparepart dipakai.
            # NULL berarti data lama yang belum di-backfill; 0 berarti
            # harga belinya memang nol saat dipakai.
            ("detail_sparepart", "harga_beli_satuan",
             "DECIMAL(12,2) NULL DEFAULT NULL"),
            # Persen komisi teknisi dari biaya jasa, diatur admin.
            ("teknisi", "persen_komisi",
             "DECIMAL(5,2) NOT NULL DEFAULT 0"),
            # Snapshot komisi dikunci saat pertama kali Selesai/Diambil,
            # supaya mengubah persen teknisi tidak mengubah riwayat.
            ("transaksi_servis", "komisi_persen_snapshot",
             "DECIMAL(5,2) NULL DEFAULT NULL"),
            ("transaksi_servis", "komisi_nominal_snapshot",
             "DECIMAL(12,2) NULL DEFAULT NULL"),
            ("transaksi_servis", "komisi_teknisi_snapshot",
             "INT NULL DEFAULT NULL"),
            # Fase 1 Batch B: IMEI terpisah dari nomor seri yang
            # sudah ada. Tidak ditampilkan penuh di halaman publik.
            ("perangkat", "imei",
             "VARCHAR(32) NULL DEFAULT NULL"),
            # Tanda tangan pelanggan saat terima unit: PNG data URI
            # tervalidasi (maks 200 KB), disimpan di DB supaya ikut
            # backup dan tidak bergantung file uploads di Railway.
            ("transaksi_servis", "tanda_tangan",
             "MEDIUMTEXT NULL DEFAULT NULL"),
            # Pola kunci layar terenkripsi AES-GCM berpenanda "v1:"
            # (keamanan.py). Hanya admin/teknisi yang bisa
            # menampilkannya; tidak pernah di publik/nota/struk.
            ("transaksi_servis", "pola_kunci",
             "VARCHAR(255) NULL DEFAULT NULL"),
        ]
        for tabel, kolom, definisi in kolom_baru:
            if _tabel_ada(cursor, mysql, tabel) and \
                    not _kolom_ada(cursor, mysql, tabel, kolom):
                cursor.execute(
                    f"ALTER TABLE {tabel} ADD COLUMN {kolom} {definisi}"
                )

        # Lebarkan kolom pola_kunci lama (VARCHAR(32)) supaya muat
        # ciphertext, lalu enkripsi pola plaintext lama. Widening
        # saja, tidak menghapus data. SQLite tidak menegakkan
        # panjang VARCHAR, jadi hanya MySQL yang perlu ALTER.
        if mysql and _tabel_ada(cursor, mysql, "transaksi_servis") and \
                _kolom_ada(cursor, mysql, "transaksi_servis", "pola_kunci"):
            cursor.execute(
                "ALTER TABLE transaksi_servis "
                "MODIFY pola_kunci VARCHAR(255) NULL DEFAULT NULL")
        if _tabel_ada(cursor, mysql, "transaksi_servis") and \
                _kolom_ada(cursor, mysql, "transaksi_servis", "pola_kunci"):
            cursor.execute(
                "SELECT id_servis, pola_kunci FROM transaksi_servis "
                "WHERE pola_kunci IS NOT NULL AND pola_kunci <> ''")
            for baris in cursor.fetchall():
                nilai = baris["pola_kunci"]
                if not str(nilai).startswith(AWALAN_POLAKUNCI):
                    cursor.execute(
                        "UPDATE transaksi_servis SET pola_kunci = %s "
                        "WHERE id_servis = %s",
                        (enkripsi_pola_kunci(nilai), baris["id_servis"]))

        # Backfill data lama (idempoten, hanya baris yang belum terisi).
        # Subquery berkorelasi dipakai supaya satu SQL jalan di MySQL
        # produksi maupun SQLite harness.
        if _tabel_ada(cursor, mysql, "detail_sparepart") and \
                _tabel_ada(cursor, mysql, "sparepart"):
            # Harga beli lama tidak tercatat, jadi memakai harga beli
            # sparepart saat migrasi pertama berjalan.
            cursor.execute(
                """UPDATE detail_sparepart
                   SET harga_beli_satuan = COALESCE((
                       SELECT s.harga_beli FROM sparepart s
                       WHERE s.id_sparepart = detail_sparepart.id_sparepart
                   ), 0)
                   WHERE harga_beli_satuan IS NULL"""
            )
        if _tabel_ada(cursor, mysql, "transaksi_servis") and \
                _tabel_ada(cursor, mysql, "teknisi"):
            # Transaksi lama yang sudah Selesai/Diambil memakai persen
            # komisi teknisi saat migrasi pertama (bawaan 0, jadi aman:
            # tidak ada komisi riwayat yang tiba-tiba muncul).
            cursor.execute(
                """UPDATE transaksi_servis
                   SET komisi_persen_snapshot = COALESCE((
                           SELECT t.persen_komisi FROM teknisi t
                           WHERE t.id_teknisi =
                                 transaksi_servis.id_teknisi
                       ), 0),
                       komisi_teknisi_snapshot = id_teknisi,
                       komisi_nominal_snapshot = ROUND(
                           COALESCE(biaya_jasa, 0) * COALESCE((
                               SELECT t.persen_komisi FROM teknisi t
                               WHERE t.id_teknisi =
                                     transaksi_servis.id_teknisi
                           ), 0) / 100, 2)
                   WHERE status_servis IN ('Selesai', 'Diambil')
                     AND komisi_persen_snapshot IS NULL"""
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
