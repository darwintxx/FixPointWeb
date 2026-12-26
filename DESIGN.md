---
version: alpha
name: "FixPoint — Linear"
colors:
  primary: "#5E6AD2"
  primary-hover: "#4F5BBD"
  background-dark: "#161618"
  surface-dark: "#1F1F21"
  raised-dark: "#2A2A2C"
  border-dark: "#2F2F31"
  border-subtle-dark: "#232325"
  text-dark: "#F4F4F5"
  text-secondary-dark: "#9B9BA4"
  background-light: "#F7F7F8"
  surface-light: "#FFFFFF"
  border-light: "#E4E4E7"
  text-light: "#17181C"
  text-secondary-light: "#5F6168"
typography:
  fontFamily: "Inter, system-ui, -apple-system, 'Segoe UI', sans-serif"
  headingWeight: 600
  headingLetterSpacing: "-0.02em"
  bodySize: "14px"
rounded:
  control: "6px"
  card: "8px"
  tag: "4px"
spacing:
  base: "4px"
  sidebar: "240px"
  row: "36px"
---

# FixPoint — arah desain Linear

FixPoint adalah alat kerja manajemen servis HP dan laptop. Tampilannya
mengikuti bahasa Linear: gelap nyaris hitam sebagai tema utama, satu aksen
indigo, border tipis, density kompak, dan hierarki dari permukaan bertingkat
bukan dari bayangan atau gradasi.

## Aturan

- Satu warna aksen: indigo `#5E6AD2` (hover `#4F5BBD`) untuk aksi utama,
  status aktif, dan fokus. Warna status (sukses/peringatan/bahaya) hanya
  untuk makna status. Oranye lama hanya hidup di dalam logo FixPoint.
- Permukaan gelap berjenjang: latar `#161618`, panel `#1F1F21`, elemen
  terangkat `#2A2A2C`, border `#2F2F31` dan border halus `#232325`.
  Tanpa glassmorphism, glow, gradasi, dan shadow berat.
- Tema terang tetap tersedia lewat toggle yang sama: latar `#F7F7F8`,
  panel putih, border `#E4E4E7`, indigo yang sama. Pilihan tersimpan dan
  tema sistem tetap dihormati.
- Inter rapat: heading weight 600 dengan tracking negatif, teks 13–14px,
  label kalimat biasa (bukan eyebrow uppercase mono).
- Density kompak ala tool: sidebar 240px, baris navigasi dan tombol
  sekitar 32–36px, radius kontrol 6px, kartu 8px, tag/status 4px dengan
  dot kecil + label.
- Mobile: topbar satu baris (judul, pencarian memanjang, tema + profil),
  navigasi bawah bisa digeser horizontal dengan semua menu tampil,
  panel aksi detail selebar layar dengan tombol grid dua kolom.
- Cetak nota selalu di kertas putih dengan teks gelap, apa pun tema layar.
- Kontras teks kecil minimal WCAG AA; teks redup dinaikkan dari token
  Linear mentah bila perlu.

## Dashboard (referensi Tasker)

Layout dashboard mengikuti referensi Tasker: sapaan + judul besar, 4 kartu
KPI status, strip data pendukung, chart aktivitas 14 hari, donut status,
panel "Pelanggan & proses servis" (pengganti alur kerja + jalan pintas),
dan panel "Perlu perhatian" (stok menipis + menunggu paling lama).
Tema terang light monochrome (putih/abu/hitam, kartu radius 16px, tombol
utama hitam); tema gelap layout sama versi Linear indigo. Semua angka
dihitung dari data transaksi asli di halaman transaksi — tidak ada
persentase naik/turun karangan. CSS dashboard berawalan `dash-*`.
