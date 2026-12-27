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
- **Login & hak akses peran** — admin (akses penuh), kasir (transaksi, pembayaran, pelanggan, perangkat, kasir penjualan; tanpa laporan laba/komisi), teknisi (lihat transaksi, ubah status, upload foto).
- **Kelola Pengguna** — buat akun, ubah peran, reset password, hapus akun.
- **Laporan** — rekap transaksi per periode, ekspor Excel dan PDF.
- **Backup database** — unduh file `.sql` setelah konfirmasi password ulang (admin saja).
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
SECRET_KEY=<hasil perintah acak di bawah>
FLASK_DEBUG=false
```

Catatan:

- `DB_PASSWORD` kosong jika memakai XAMPP bawaan (user `root` tanpa password). Isi jika MySQL kamu memakai password.
- `SECRET_KEY` wajib acak dan minimal 32 karakter. Buat dengan `python -c "import secrets; print(secrets.token_hex(32))"` atau `openssl rand -hex 32`, lalu tempel hasilnya. Nilai contoh, kosong, pendek, atau berawalan `ganti_` ditolak aplikasi. Di Railway isi lewat menu **Variables**. Mengganti `SECRET_KEY` membuat semua pengguna logout dan pola kunci terenkripsi tidak terbaca, kecuali `POLA_KUNCI_ENCRYPTION_KEY` diisi terpisah (lihat `.env.example`).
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

Buka **http://127.0.0.1:5000** di browser. Pada kunjungan pertama kamu diarahkan ke halaman **setup admin** — isi nama, username, dan password (minimal 12 karakter). Setelah akun pertama dibuat, halaman setup otomatis tertutup dan selanjutnya kamu login seperti biasa.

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

## Keamanan

- Login dan cek nota dibatasi rate limit berbasis database: login terkunci sementara setelah 5 kali gagal dalam 15 menit per IP dan username (20 kali per IP), cek nota setelah 10 kali gagal per IP dan nomor nota (30 kali per IP). Kegagalan login dicatat di log server tanpa password.
- Password baru atau yang diubah minimal 12 karakter. Akun lama dengan password lebih pendek tetap bisa login.
- Cookie sesi `Secure` (kecuali pengembangan lokal http), `HttpOnly`, `SameSite=Lax`, umur maksimal 12 jam. Header HSTS, CSP, `X-Content-Type-Options`, `X-Frame-Options`, dan `Referrer-Policy` dipasang di semua respons.
- Foto kondisi unit disimpan di folder privat `uploads_private/` (atau `FOTO_UPLOAD_DIR`), bukan folder static publik, dan hanya disajikan lewat route yang wajib login. Isi file diverifikasi dari magic bytes JPG/PNG/WebP. Foto lama di `static/uploads/` tetap terbaca lewat route login, tetapi akses langsung ke `/static/uploads/...` diblokir. Di Railway tanpa volume persisten, file foto bisa hilang saat redeploy, sama seperti sebelumnya.
- Pola kunci layar dienkripsi AES-256-GCM (format tersimpan berawalan `v1:`) dengan kunci dari `POLA_KUNCI_ENCRYPTION_KEY` atau turunan `SECRET_KEY`. Hanya admin dan teknisi yang bisa menampilkannya; kasir hanya mencatat saat menerima unit. Pola tidak tampil di nota, struk, halaman publik, atau persetujuan. Backup memuat pola dalam keadaan terenkripsi, jadi backup hanya terbaca polanya bila kunci yang sama masih dipakai.
- Laporan laba, modal, margin, dan komisi teknisi hanya untuk admin. Kasir tetap bisa transaksi servis, pembayaran, pelanggan, perangkat, nota, dan kasir penjualan.
- Backup database wajib konfirmasi password admin lewat POST. File backup berisi data pelanggan, hash password, tanda tangan, dan pola kunci terenkripsi: simpan offline di tempat terenkripsi, jangan kirim lewat WhatsApp atau email.
- Versi dependensi di `requirements.txt` dikunci persis ke versi yang teruji.
