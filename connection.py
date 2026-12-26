import mysql.connector
from config import Config


def get_connection():
    """Membuat koneksi MySQL berdasarkan pengaturan di config.py."""
    try:
        return mysql.connector.connect(
            host=Config.DB_HOST,
            port=Config.DB_PORT,
            user=Config.DB_USER,
            password=Config.DB_PASSWORD,
            database=Config.DB_NAME
        )
    except mysql.connector.Error as error:
        print(f"Koneksi database gagal: {error}")
        return None
