import mysql.connector
from config import Config

DB_NAME = Config.DB_NAME

connection = mysql.connector.connect(
    host=Config.DB_HOST,
    port=Config.DB_PORT,
    user=Config.DB_USER,
    password=Config.DB_PASSWORD
)
cursor = connection.cursor()

try:
    cursor.execute(
        f"CREATE DATABASE IF NOT EXISTS `{DB_NAME}` "
        "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
    )
    cursor.execute(f"USE `{DB_NAME}`")

    statements = [
        """CREATE TABLE IF NOT EXISTS pengguna (
            id_pengguna INT AUTO_INCREMENT PRIMARY KEY,
            username VARCHAR(50) NOT NULL UNIQUE,
            nama VARCHAR(100),
            password_hash VARCHAR(255) NOT NULL,
            peran VARCHAR(20) NOT NULL DEFAULT 'admin',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        ) ENGINE=InnoDB""",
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
            imei VARCHAR(32),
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
            tanda_tangan MEDIUMTEXT,
            pola_kunci VARCHAR(255),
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
        """CREATE TABLE IF NOT EXISTS pembayaran (
            id_pembayaran INT AUTO_INCREMENT PRIMARY KEY,
            id_servis INT NOT NULL,
            jumlah DECIMAL(12,2) NOT NULL,
            metode VARCHAR(20) NOT NULL DEFAULT 'Tunai',
            keterangan VARCHAR(255),
            tanggal TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            dibuat_oleh VARCHAR(50),
            CONSTRAINT fk_pembayaran_transaksi FOREIGN KEY (id_servis)
                REFERENCES transaksi_servis(id_servis)
                ON UPDATE CASCADE ON DELETE CASCADE
        ) ENGINE=InnoDB""",
        """CREATE TABLE IF NOT EXISTS riwayat_status (
            id_riwayat INT AUTO_INCREMENT PRIMARY KEY,
            id_servis INT NOT NULL,
            status_lama VARCHAR(30),
            status_baru VARCHAR(30) NOT NULL,
            catatan VARCHAR(255),
            diubah_oleh VARCHAR(50),
            waktu TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            CONSTRAINT fk_riwayat_transaksi FOREIGN KEY (id_servis)
                REFERENCES transaksi_servis(id_servis)
                ON UPDATE CASCADE ON DELETE CASCADE
        ) ENGINE=InnoDB""",
        """CREATE TABLE IF NOT EXISTS riwayat_stok (
            id_riwayat_stok INT AUTO_INCREMENT PRIMARY KEY,
            id_sparepart INT NOT NULL,
            perubahan INT NOT NULL,
            stok_sesudah INT NOT NULL,
            keterangan VARCHAR(255),
            oleh VARCHAR(50),
            waktu TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            CONSTRAINT fk_riwayat_stok_sparepart FOREIGN KEY (id_sparepart)
                REFERENCES sparepart(id_sparepart)
                ON UPDATE CASCADE ON DELETE CASCADE
        ) ENGINE=InnoDB""",
        """CREATE TABLE IF NOT EXISTS penjualan (
            id_penjualan INT AUTO_INCREMENT PRIMARY KEY,
            nama_pembeli VARCHAR(100),
            total DECIMAL(12,2) NOT NULL DEFAULT 0,
            bayar DECIMAL(12,2) NOT NULL DEFAULT 0,
            kembalian DECIMAL(12,2) NOT NULL DEFAULT 0,
            metode VARCHAR(20) NOT NULL DEFAULT 'Tunai',
            dibuat_oleh VARCHAR(50),
            waktu TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        ) ENGINE=InnoDB""",
        """CREATE TABLE IF NOT EXISTS detail_penjualan (
            id_detail_penjualan INT AUTO_INCREMENT PRIMARY KEY,
            id_penjualan INT NOT NULL,
            id_sparepart INT,
            nama_sparepart VARCHAR(100) NOT NULL,
            satuan VARCHAR(20),
            jumlah INT NOT NULL,
            harga_jual_satuan DECIMAL(12,2) NOT NULL DEFAULT 0,
            harga_beli_satuan DECIMAL(12,2) NOT NULL DEFAULT 0,
            subtotal DECIMAL(12,2) NOT NULL DEFAULT 0,
            CONSTRAINT fk_detail_penjualan_penjualan FOREIGN KEY (id_penjualan)
                REFERENCES penjualan(id_penjualan)
                ON UPDATE CASCADE ON DELETE CASCADE,
            CONSTRAINT fk_detail_penjualan_sparepart FOREIGN KEY (id_sparepart)
                REFERENCES sparepart(id_sparepart)
                ON UPDATE CASCADE ON DELETE SET NULL
        ) ENGINE=InnoDB""",
        """CREATE TABLE IF NOT EXISTS persetujuan_estimasi (
            id_persetujuan INT AUTO_INCREMENT PRIMARY KEY,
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
            kedaluwarsa_pada DATETIME,
            dijawab_pada DATETIME,
            CONSTRAINT fk_persetujuan_transaksi FOREIGN KEY (id_servis)
                REFERENCES transaksi_servis(id_servis)
                ON UPDATE CASCADE ON DELETE CASCADE
        ) ENGINE=InnoDB""",
        """CREATE TABLE IF NOT EXISTS foto_transaksi (
            id_foto INT AUTO_INCREMENT PRIMARY KEY,
            id_servis INT NOT NULL,
            nama_file VARCHAR(255) NOT NULL,
            jenis VARCHAR(20) NOT NULL DEFAULT 'diterima',
            keterangan VARCHAR(255),
            waktu TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            CONSTRAINT fk_foto_transaksi FOREIGN KEY (id_servis)
                REFERENCES transaksi_servis(id_servis)
                ON UPDATE CASCADE ON DELETE CASCADE
        ) ENGINE=InnoDB""",
        """CREATE TABLE IF NOT EXISTS percobaan_akses (
            id_percobaan INT AUTO_INCREMENT PRIMARY KEY,
            jenis VARCHAR(32) NOT NULL,
            kunci_hash CHAR(64) NOT NULL,
            waktu DATETIME NOT NULL,
            INDEX idx_percobaan_akses_kunci (jenis, kunci_hash, waktu)
        ) ENGINE=InnoDB"""
    ]

    for statement in statements:
        cursor.execute(statement)
    connection.commit()
    print("Database dan 14 tabel FixPoint berhasil diperiksa/dibuat.")
finally:
    cursor.close()
    connection.close()
