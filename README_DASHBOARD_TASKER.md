# Patch Dashboard Tasker FixPoint

Rombak layout dashboard seperti referensi Tasker: KPI status, chart
aktivitas 14 hari, donut status, panel Pelanggan & proses servis
(mengganti Alur kerja servis + Jalan pintas), dan Perlu perhatian.

Cara pakai: timpa file patch ini ke folder FixPoint yang sekarang live
(versi Linear), lalu hard refresh browser (Ctrl+Shift+R). Tidak perlu
restart Flask, tidak ada perubahan backend/database/CRUD.

File: templates/dashboard.html, templates/transaksi/index.html
(atribut data-estimasi/data-jenis untuk dashboard),
static/css/style.css, static/js/app.js, DESIGN.md.
