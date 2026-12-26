# FixPoint — Patch Linear

Revisi tampilan FixPoint mengikuti arah Linear (`DESIGN.md` di root):
dark-first nyaris hitam, satu aksen indigo `#5E6AD2`, border tipis,
density kompak, tema terang Linear-ish tetap tersedia lewat toggle yang sama.

## Cara menerapkan (patch saja)

1. Salin isi `FixPoint_PatchLinear.zip` ke folder project FixPoint yang
   sekarang berjalan, timpa file yang sama. Yang berubah hanya
   `templates/`, `static/css/style.css`, `static/js/app.js`, ditambah
   `DESIGN.md` dan file ini.
2. Backend Flask, database MySQL, route, dan fitur CRUD tidak berubah,
   jadi tidak perlu migrasi dan data tetap aman.
3. Muat ulang halaman dengan hard refresh (Ctrl+Shift+R) agar CSS baru
   terbaca. Restart Flask tidak wajib untuk perubahan tampilan ini,
   tetapi aman dilakukan bila tampilan belum berubah.

## Catatan

- Pilihan tema tersimpan dan tema sistem tetap dihormati; kunjungan
  pertama mengikuti sistem seperti sebelumnya.
- Cetak nota tetap di kertas putih dengan teks gelap.
- Paket penuh `FixPointWeb_Linear_Full.zip` berisi seluruh project siap
  jalan (tanpa `.env` asli dan tanpa data), untuk pemasangan baru.
