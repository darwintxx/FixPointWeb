# FixPoint — Manajemen Servis HP dan Laptop

FixPoint adalah aplikasi web untuk mengelola usaha servis HP dan laptop: data pelanggan, perangkat, teknisi, sparepart, transaksi servis, pembayaran, sampai laporan. Dibangun dengan **Python (Flask) + MySQL** dengan struktur **OOP** (models dan routes terpisah per modul).

## Fitur

- **Dashboard** — ringkasan antrean servis dan peringatan sparepart yang stoknya menipis.
- **Pelanggan, Perangkat, Teknisi, Sparepart** — CRUD lengkap dengan pencarian.
- **Transaksi Servis** — terima servis, ubah status (Menunggu → Diproses → Menunggu Sparepart → Selesai → Diambil / Dibatalkan), tambah sparepart dengan stok berkurang otomatis, riwayat perubahan status, foto kondisi unit saat diterima dan setelah selesai.
- **Pembayaran** — uang muka (DP), catat pembayaran Tunai/Transfer/QRIS, sisa tagihan, status Lunas / Belum Lunas / Belum Bayar.
- **Garansi servis** — masa garansi (bawaan 30 hari) dihitung sejak servis selesai, tampil di nota dan halaman cek nota.
- **Notifikasi WhatsApp** — tombol Kirim WA membuka chat pelanggan dengan pesan siap kirim sesuai status servis.
- **Cek Nota publik** — pelanggan mengecek status servisnya sendiri lewat nomor nota + nomor HP terdaftar, tanpa login.
- **Cetak Nota** — nota siap cetak dari halaman detail transaksi.
- **Login & hak akses peran** — admin (akses penuh), kasir (transaksi, pembayaran, pelanggan, perangkat, laporan), teknisi (lihat transaksi, ubah status, upload foto).
- **Kelola Pengguna** — buat akun, ubah peran, reset password, hapus akun.
- **Laporan** — rekap transaksi per periode, ekspor Excel dan PDF.
- **Backup database** — unduh file `.sql` sekali klik (admin saja).
- **Tema terang/gelap** dan bisa diakses dari HP di jaringan WiFi yang sama.

## Struktur Project

```text
FixPoint/
├── app.py                  # Entry point aplikasi
├── config.py               # Konfigurasi (dibaca dari .env)
├── connection.py           # Koneksi ke MySQL
├── create_database.py      # Membuat database + semua tabel
├── requirements.txt        # Daftar library Python
├── .env.example            # Contoh file konfigurasi
├── models/                 # Model OOP per modul (BaseModel, Pelanggan, Transaksi, dll)
├── routes/                 # Route/blueprint per modul (auth, transaksi, laporan, dll)
├── templates/              # Template HTML (Jinja2)
└── static/                 # CSS, JavaScript, logo, dan folder upload foto
```

## Prasyarat

- **Python 3.10+** — unduh di https://www.python.org/downloads/ (centang "Add Python to PATH" saat install di Windows).
- **MySQL** — paling gampang pakai **XAMPP** (https://www.apachefriends.org/), lalu nyalakan modul **MySQL** dari XAMPP Control Panel.
- **Git** (opsional, untuk clone dari GitHub).

## Cara Menerapkan dan Menjalankan

### 1. Ambil project-nya

```bash
git clone https://github.com/<username>/<nama-repo>.git
cd <nama-repo>
```

Atau unduh ZIP dari GitHub (tombol **Code → Download ZIP**), ekstrak, lalu buka foldernya di terminal / VS Code.

### 2. Buat virtual environment (disarankan)

```bash
python -m venv venv
```

Aktifkan:

- Windows (PowerShell/CMD): `venv\Scripts\activate`
- macOS/Linux: `source venv/bin/activate`

### 3. Install library

```bash
pip install -r requirements.txt
```

### 4. Buat file konfigurasi `.env`

Salin `.env.example` menjadi `.env`, lalu isi sesuai MySQL kamu:

```env
DB_HOST=localhost
DB_PORT=3306
DB_USER=root
DB_PASSWORD=
DB_NAME=db_fixpoint_web
SECRET_KEY=ganti_dengan_teks_acak_yang_panjang
FLASK_DEBUG=false
```

Catatan:

- `DB_PASSWORD` kosong jika memakai XAMPP bawaan (user `root` tanpa password). Isi jika MySQL kamu memakai password.
- `SECRET_KEY` isi teks acak panjang, jangan dibagikan ke siapa pun.
- File `.env` **jangan** di-commit ke GitHub (sudah dicegah oleh `.gitignore`).

### 5. Buat database dan tabel

Pastikan MySQL sudah menyala, lalu jalankan:

```bash
python create_database.py
```

Script ini membuat database `db_fixpoint_web` beserta semua tabelnya. Aman dijalankan ulang — tabel yang sudah ada tidak dihapus.

### 6. Jalankan aplikasi

```bash
python app.py
```

Terminal akan menampilkan alamatnya, contoh:

```text
FixPoint berjalan:
  Di laptop ini : http://127.0.0.1:5000
  Dari HP (WiFi yang sama): http://192.168.1.10:5000
```

### 7. Buat akun admin pertama

Buka **http://127.0.0.1:5000** di browser. Pada kunjungan pertama kamu diarahkan ke halaman **setup admin** — isi nama, username, dan password (minimal 8 karakter). Setelah akun pertama dibuat, halaman setup otomatis tertutup dan selanjutnya kamu login seperti biasa.

Akun tambahan (kasir/teknisi) dibuat dari menu **Pengguna** setelah login sebagai admin.

## Mengakses dari HP

1. Sambungkan HP ke **WiFi yang sama** dengan laptop.
2. Buka alamat yang dicetak terminal, contoh `http://192.168.1.10:5000`.
3. **Penting:** ketik lengkap dengan `http://` di depan. Jika browser HP memaksa `https://`, halaman tidak akan terbuka — matikan opsi "Selalu gunakan koneksi aman" di setelan Chrome HP.
4. Jika HP tidak bisa tersambung, izinkan Python lewat **Windows Firewall** (pilih *Allow access* untuk jaringan Private saat popup muncul).
5. Alamat IP laptop bisa berubah setelah ganti WiFi — selalu cek cetakan terminal setiap menjalankan `python app.py`.

Pelanggan juga bisa mengecek status servisnya dari HP lewat alamat yang sama ditambah `/cek-nota`, contoh `http://192.168.1.10:5000/cek-nota`.

## Hak Akses Peran

| Fitur | Admin | Kasir | Teknisi |
|---|:---:|:---:|:---:|
| Dashboard & pencarian | ✅ | ✅ | ✅ |
| Lihat transaksi, ubah status, foto unit | ✅ | ✅ | ✅ |
| Buat/edit/hapus transaksi & pembayaran | ✅ | ✅ | ❌ |
| Pelanggan & perangkat | ✅ | ✅ | ❌ |
| Master teknisi & sparepart | ✅ | ❌ | ❌ |
| Laporan & ekspor | ✅ | ✅ | ❌ |
| Kelola pengguna & backup database | ✅ | ❌ | ❌ |

## Backup dan Restore

- **Backup:** login sebagai admin → menu profil / Kelola Pengguna → **Backup Database (.sql)**. Simpan file-nya di tempat aman karena berisi seluruh data.
- **Restore:** buka phpMyAdmin → pilih database `db_fixpoint_web` → tab **Import** → pilih file backup → **Go**.

## Troubleshooting

| Masalah | Penyebab & solusi |
|---|---|
| `Can't connect to MySQL server` | MySQL belum menyala. Nyalakan modul MySQL di XAMPP, lalu jalankan lagi. |
| `Access denied for user` | `DB_USER` / `DB_PASSWORD` di `.env` tidak cocok dengan MySQL kamu. |
| `ModuleNotFoundError: No module named 'flask'` | Library belum terinstall atau venv belum aktif. Aktifkan venv lalu `pip install -r requirements.txt`. |
| Port 5000 sudah dipakai | Tutup aplikasi lain yang memakai port 5000, atau ubah port di `app.py`. |
| Dari HP muncul error / log acak di terminal | Browser HP membuka `https://`. Pakai `http://` dan matikan "Selalu gunakan koneksi aman" di Chrome HP. |
| Lupa password admin | Reset lewat akun admin lain di menu Pengguna. Jika hanya ada satu akun, hubungi pengelola database untuk menghapus baris akun di tabel `pengguna` lewat phpMyAdmin, lalu buka aplikasi untuk setup ulang. |

## Catatan Keamanan

- Jangan commit file `.env`, file backup `.sql`, dan foto upload pelanggan ke GitHub — semuanya sudah masuk `.gitignore`.
- Aplikasi ini dirancang untuk jaringan lokal (localhost / WiFi yang sama). Jika ingin dibuka ke internet, gunakan server produksi (mis. Gunicorn + reverse proxy HTTPS), jangan memakai server bawaan Flask.
- Ganti `SECRET_KEY` dan password admin dengan yang kuat, apalagi jika diakses dari HP di WiFi bersama.
