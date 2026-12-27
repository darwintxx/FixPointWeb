---
version: alpha
name: "FixPoint: B2B Service"
style: "Minimalism & Swiss Style"
pattern: "App Shell (sidebar + filterable data table + detail panel)"
colors:
  primary: "#0F172A"
  secondary: "#334155"
  accent-cta: "#0369A1"
  background-light: "#F8FAFC"
  foreground-light: "#020617"
  card-light: "#FFFFFF"
  muted-light: "#E8ECF1"
  muted-foreground-light: "#475569"
  border-light: "#E2E8F0"
  background-dark: "#0F172A"
  card-dark: "#1B2336"
  muted-dark: "#272F42"
  muted-foreground-dark: "#94A3B8"
  border-dark: "#334155"
  foreground-dark: "#F8FAFC"
  accent-dark: "#38BDF8"
  destructive: "#DC2626"
typography:
  fontFamily: "Inter, system-ui, -apple-system, 'Segoe UI', sans-serif"
  headingWeight: 650
  headingLetterSpacing: "-0.02em"
  bodySize: "14px"
rounded:
  control: "10px"
  card: "14px"
  card-mobile: "18px"
  tag: "999px"
spacing:
  base: "4px"
  sidebar: "240px"
  touch-target-mobile: "44px"
---

# FixPoint: sistem warna B2B Service

FixPoint adalah alat kerja manajemen servis HP dan laptop. Arah desainnya
Minimalism & Swiss Style dari UI/UX Pro Max: bersih, fungsional, berbasis
grid, sans-serif, pola App Shell. **Satu sistem warna dipakai desktop dan
mobile**, terang dan gelap; yang berbeda hanya layoutnya (app shell
sidebar di desktop, gaya aplikasi kartu + bottom nav di mobile).

## Token warna

Tema terang:

- Navy `#0F172A`: tombol utama, chip filter aktif, tombol + melayang,
  ujung gelap gradasi hero.
- Slate `#334155`: hover tombol utama, teks sekunder kuat.
- Biru CTA `#0369A1`: tautan, fokus, nav aktif, ikon aksen, ujung terang
  gradasi hero dan bar progres.
- Latar `#F8FAFC`, kartu `#FFFFFF`, permukaan redup `#E8ECF1`,
  border `#E2E8F0`, teks `#020617`, teks redup `#475569`.

Tema gelap:

- Latar `#0F172A`, kartu `#1B2336`, permukaan redup `#272F42`,
  border `#334155`, teks `#F8FAFC`, teks redup `#94A3B8`.
- Aksen biru dinaikkan ke `#38BDF8` agar kontras di atas kartu gelap.
- Tombol utama berbalik: permukaan `#F8FAFC`, teks navy `#0F172A`.
- Gradasi hero tetap navy ke biru `#0F172A` ke `#0369A1` di kedua tema.

Logo FixPoint (biru `#1E40AF` + titik oranye) tidak berubah. Oranye hanya
aksen kecil logo dan status Menunggu, bukan warna utama.

## Aturan pemakaian

- Tombol utama selalu navy di tema terang, desktop maupun mobile; tidak
  ada lagi hitam pekat desktop atau gradasi ungu mobile.
- Gradasi hanya satu keluarga navy-biru, dipakai di hero beranda mobile
  dan bar progres pembayaran/rincian biaya. Tanpa gradasi ungu, glass,
  atau glow.
- Warna status sama di semua tampilan: Menunggu oranye, Diproses biru,
  Menunggu Sparepart amber, Selesai hijau, Diambil toska, Dibatalkan
  merah. Tokennya `--stage-*` (titik/garis/donut) dan `--status-*`
  (teks pill + latar pastelnya).
- WhatsApp tetap hijau, hapus/destruktif tetap merah tenang (`#DC2626`
  untuk yang solid, teks merah gelap di latar pastel untuk yang outline).
- Ikon pastel mobile diturunkan saturasinya ke keluarga navy-biru-abu;
  ikon status tetap terbaca warnanya.
- Kontras teks minimal 4.5:1, ikon SVG (bukan emoji), hover 150-300ms,
  fokus terlihat, `prefers-reduced-motion` dihormati, responsif
  375/768/1024/1440.
- Cetak nota selalu di kertas putih dengan teks gelap, apa pun tema layar.
- `theme_color` manifest dan meta tema: navy `#0F172A`.

## Layout (tidak berubah oleh sistem warna ini)

Desktop: sidebar 240px, topbar pencarian, dashboard Tasker (KPI, chart
aktivitas 14 hari, donut status, panel Pelanggan & proses servis, panel
Perlu perhatian), detail transaksi dengan panel aksi kanan. Mobile
(≤860px): beranda hero + kartu status, kartu transaksi berkelompok
tanggal, bottom nav Beranda/Servis/+/Sparepart/Menu, lonceng notifikasi
di topbar, ganti tema di sheet Menu. Semua angka dari data asli; tidak
ada persentase karangan.

## Catatan audit antislop (2026-12-27)

Dial: ENERGY 1 (alat kerja tenang), RHYTHM 2 (hierarki KPI dan panel
aksi jelas), MOTION 1 (transisi pendek, sheet dan toast saja).

Alasan tiap keputusan yang terlihat:

- Gradasi navy-biru: menandai satu elemen fokus per layar (hero mobile,
  bar terbayar). Bukan latar halaman dan tidak dipakai di kartu biasa.
- Shadow: hanya elemen melayang (hero, tombol +, bottom nav, sheet,
  dialog). Kartu biasa cukup border dan latar, agar elevasi terbaca.
- Radius: kontrol 8-12px, kartu 14px desktop dan 18px mobile, sheet
  24px, pill hanya status dan chip. Satu skala, bukan acak per komponen.
- Ikon: SVG garis satu keluarga untuk navigasi dan status; tanpa emoji.
  Kotak pastel di belakang ikon membedakan jenis transaksi dan menu.
- Label uppercase: hanya label data fungsional (kepala tabel, nomor
  nota, ringkasan biaya) dengan tracking 0.04em. Bukan eyebrow dekoratif.
- Panel aksi detail bersarang di kartu header: memisahkan zona aksi dari
  identitas unit, dengan Hapus dipisah agar tidak tertekan tanpa sengaja.
- Warna status tidak berdiri sendiri: selalu ada teks statusnya.

Hasil audit: em dash di copy UI diganti titik dua/titik/strip biasa,
kontras tombol WhatsApp mobile dan label tahap Menunggu/Sparepart
diperbaiki ke minimal 4.5:1, target sentuh mobile minimal 44px, fokus
Tab terperangkap di sheet menu/notifikasi, font dimuat lewat link
(bukan @import), gambar logo dan foto unit punya dimensi.
