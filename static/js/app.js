"use strict";
/* FixPoint UI: hanya lapisan tampilan.
   Tidak ada endpoint baru: board dashboard membaca halaman /transaksi
   yang sudah dirender Flask, lalu mengelompokkan barisnya per status. */

document.addEventListener("DOMContentLoaded", () => {
  initThemeToggle();

  const today = document.getElementById("todayLabel");
  if (today) {
    today.textContent = new Intl.DateTimeFormat("id-ID", {
      weekday: "long", day: "numeric", month: "long", year: "numeric",
    }).format(new Date());
  }

  // Tekan "/" untuk fokus ke pencarian global.
  document.addEventListener("keydown", (e) => {
    const tag = document.activeElement?.tagName;
    if (e.key === "/" && !["INPUT", "TEXTAREA", "SELECT"].includes(tag)) {
      e.preventDefault();
      document.getElementById("globalSearch")?.focus();
    }
  });

  // Toast flash message: bisa ditutup, hilang sendiri setelah 5 detik.
  document.querySelectorAll(".toast-msg").forEach((toast) => {
    const close = () => toast.remove();
    toast.querySelector(".toast-close")?.addEventListener("click", close);
    setTimeout(close, 5000);
  });

  // Konfirmasi hapus memakai modal sendiri (dialog confirm() bawaan
  // browser kadang tertahan di sebagian browser/otomasi), lalu beri
  // umpan balik "memproses" pada tombol submit form POST agar pengguna
  // tahu kiriman sedang jalan dan tidak klik dua kali.
  const dialog = document.getElementById("confirmDialog");
  const dialogText = document.getElementById("confirmDialogText");
  const dialogYes = document.getElementById("confirmDialogYes");
  const dialogNo = document.getElementById("confirmDialogNo");
  let formMenunggu = null;
  if (dialog && dialogYes && dialogNo) {
    dialogNo.addEventListener("click", () => dialog.close());
    dialogYes.addEventListener("click", () => {
      dialog.close();
      if (formMenunggu) {
        formMenunggu.dataset.confirmed = "1";
        formMenunggu.requestSubmit();
        formMenunggu = null;
      }
    });
  }
  document.querySelectorAll("form").forEach((form) => {
    form.addEventListener("submit", (e) => {
      if (form.dataset.confirm && form.dataset.confirmed !== "1") {
        e.preventDefault();
        if (dialog && typeof dialog.showModal === "function") {
          formMenunggu = form;
          if (dialogText) dialogText.textContent = form.dataset.confirm;
          dialog.showModal();
          dialogNo?.focus();
        } else if (window.confirm(form.dataset.confirm)) {
          form.dataset.confirmed = "1";
          form.requestSubmit();
        }
        return;
      }
      if ((form.method || "get").toLowerCase() !== "post") return;
      // Tombol yang benar-benar diklik (submitter), bukan tombol
      // pertama di form. Menonaktifkannya langsung di handler ini
      // membuat browser mengecualikan name/value tombol itu dari
      // data yang dikirim (bug persetujuan estimasi: field jawaban
      // hilang), jadi penonaktifan ditunda sampai data form selesai
      // dikumpulkan browser.
      const btn = e.submitter
        || form.querySelector('button[type="submit"], button:not([type])');
      if (btn && !btn.disabled) {
        btn.dataset.labelAsli = btn.textContent;
        btn.textContent = "Memproses…";
        setTimeout(() => { btn.disabled = true; }, 0);
        // Jaga-jaga bila halaman tidak berpindah (mis. validasi server),
        // tombol hidup lagi setelah beberapa detik.
        setTimeout(() => {
          btn.disabled = false;
          if (btn.dataset.labelAsli) btn.textContent = btn.dataset.labelAsli;
        }, 8000);
      }
    });
  });

  // Select status berubah -> tombol Simpan menonjol, belum terkirim.
  document.querySelectorAll(".status-form select").forEach((select) => {
    select.addEventListener("change", () => {
      select.form?.classList.add("is-dirty");
    });
  });

  initMenuSheet();
  initNotifications();
  initMobileJobGroups();
  initDashboard();
});

/* Tab tetap di dalam sheet yang terbuka, tidak bocor ke halaman
   di belakangnya. Escape dan klik backdrop tetap menutup. */
function trapSheetFocus(sheet, e) {
  if (e.key !== "Tab" || sheet.hidden) return;
  const items = [...sheet.querySelectorAll(
    'a[href], button:not(:disabled), input:not(:disabled), ' +
    'select:not(:disabled), textarea:not(:disabled), [tabindex]:not([tabindex="-1"])'
  )].filter((el) => el.getClientRects().length > 0);
  if (!items.length) return;
  const first = items[0];
  const last = items[items.length - 1];
  if (e.shiftKey && document.activeElement === first) {
    e.preventDefault();
    last.focus();
  } else if (!e.shiftKey && document.activeElement === last) {
    e.preventDefault();
    first.focus();
  } else if (!sheet.contains(document.activeElement)) {
    e.preventDefault();
    first.focus();
  }
}

/* Sheet Menu mobile: semua menu + Cek Nota + Keluar. */
function initMenuSheet() {
  const btn = document.getElementById("menuSheetBtn");
  const sheet = document.getElementById("menuSheet");
  const backdrop = document.getElementById("menuSheetBackdrop");
  const closeBtn = document.getElementById("menuSheetClose");
  if (!btn || !sheet || !backdrop) return;
  const setOpen = (open) => {
    if (open) window.__closeNotifSheet?.();
    sheet.hidden = !open;
    backdrop.hidden = !open;
    btn.setAttribute("aria-expanded", String(open));
    document.body.classList.toggle("menu-sheet-open", open);
    if (open) closeBtn?.focus();
    else btn.focus();
  };
  window.__closeMenuSheet = () => { if (!sheet.hidden) setOpen(false); };
  btn.addEventListener("click", () => setOpen(sheet.hidden));
  closeBtn?.addEventListener("click", () => setOpen(false));
  backdrop.addEventListener("click", () => setOpen(false));
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !sheet.hidden) setOpen(false);
    trapSheetFocus(sheet, e);
  });
}

/* Kartu transaksi mobile dikelompokkan Hari Ini / Kemarin / tanggal,
   urut tanggal masuk terbaru. Hanya menyusun ulang tampilan kartu. */
function initMobileJobGroups() {
  const list = document.getElementById("mJobList");
  if (!list) return;
  const cards = [...list.querySelectorAll(".m-job")];
  if (!cards.length) return;
  cards.sort((a, b) =>
    String(b.dataset.mDate).localeCompare(String(a.dataset.mDate)) ||
    (+b.dataset.mId - +a.dataset.mId));
  const today = new Date(); today.setHours(0, 0, 0, 0);
  const yesterday = new Date(today); yesterday.setDate(yesterday.getDate() - 1);
  const label = (value) => {
    const d = dashDate(value);
    if (!d) return "Tanpa tanggal";
    if (dashKey(d) === dashKey(today)) return "Hari Ini";
    if (dashKey(d) === dashKey(yesterday)) return "Kemarin";
    return new Intl.DateTimeFormat("id-ID",
      { day: "numeric", month: "short", year: "numeric" }).format(d);
  };
  let lastLabel = null;
  cards.forEach((card) => {
    const text = label(card.dataset.mDate);
    if (text !== lastLabel) {
      const head = document.createElement("p");
      head.className = "m-job-group";
      head.textContent = text;
      list.appendChild(head);
      lastLabel = text;
    }
    list.appendChild(card);
  });
}

// Tombol tema: di desktop tetap ikon topbar, di mobile pindah ke sheet
// Menu. Keduanya tersinkron; pilihan disimpan, kunjungan pertama ikut
// sistem (tema awal diterapkan skrip kecil di <head> base.html).
function initThemeToggle() {
  const btn = document.getElementById("themeToggle");
  const menuBtn = document.getElementById("menuThemeBtn");
  const menuLabel = document.getElementById("menuThemeLabel");
  const menuState = document.getElementById("menuThemeState");
  if (!btn && !menuBtn) return;
  const sync = () => {
    const dark = document.documentElement.dataset.theme === "dark";
    btn?.setAttribute("aria-pressed", String(dark));
    if (btn) btn.title = dark ? "Ganti ke tema terang" : "Ganti ke tema gelap";
    menuBtn?.setAttribute("aria-pressed", String(dark));
    if (menuLabel) menuLabel.textContent = dark ? "Tema terang" : "Tema gelap";
    if (menuState) menuState.textContent = dark
      ? "Sekarang tema gelap" : "Sekarang tema terang";
  };
  const toggle = () => {
    const dark = document.documentElement.dataset.theme !== "dark";
    if (dark) {
      document.documentElement.dataset.theme = "dark";
    } else {
      delete document.documentElement.dataset.theme;
    }
    try {
      localStorage.setItem("fixpoint-theme", dark ? "dark" : "light");
    } catch { /* penyimpanan tidak tersedia: tema berlaku sesi ini saja */ }
    sync();
  };
  sync();
  btn?.addEventListener("click", toggle);
  menuBtn?.addEventListener("click", toggle);
}

/* Notifikasi desktop + mobile: satu tombol, satu panel, satu daftar.
   Diturunkan dari data asli daftar transaksi yang sudah ada (baris
   [data-job]) dan stok sparepart ([data-sparepart], hanya bila peran
   berhak membuka halaman sparepart). Tidak ada endpoint baru dan tidak
   ada notifikasi karangan. Status dibaca disimpan di localStorage per
   id+jenis, jadi badge kedua tampilan selalu sinkron. Di desktop
   panelnya dropdown dari lonceng, di mobile sheet bawah. */
const NOTIF_READ_KEY = "fixpoint-notif-read";
const NOTIF_ICONS = {
  selesai: '<path d="m5 13 4 4L19 7"/><circle cx="12" cy="12" r="9"/>',
  estimasi: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  menunggu: '<path d="M6 3h12M6 21h12M8 3c0 5 8 5 8 9s-8 4-8 9M16 3c0 5-8 5-8 9s8 4 8 9"/>',
  "belum-lunas": '<rect x="3" y="6" width="18" height="13" rx="2"/><path d="M3 10h18M7 15h4"/>',
  stok: '<path d="M4 7.5 12 3l8 4.5v9L12 21l-8-4.5z"/><path d="m4.5 7.8 7.5 4.3 7.5-4.3M12 12v9"/>',
};

function notifReadSet() {
  try {
    return new Set(JSON.parse(localStorage.getItem(NOTIF_READ_KEY) || "[]"));
  } catch { return new Set(); }
}
function notifSaveRead(set) {
  try {
    localStorage.setItem(NOTIF_READ_KEY, JSON.stringify([...set].slice(-300)));
  } catch { /* abaikan: badge berlaku sesi ini saja */ }
}
function notifDaysAgo(dateStr) {
  const d = dashDate(dateStr);
  if (!d) return null;
  const today = new Date(); today.setHours(0, 0, 0, 0);
  return Math.round((today - d) / 86400000);
}
function notifWhen(days) {
  if (days === null) return "";
  if (days <= 0) return "Hari ini";
  if (days === 1) return "Kemarin";
  return `${days} hari lalu`;
}
const notifRupiah = (n) => "Rp " + Math.round(n).toLocaleString("id-ID");

function buildNotifications(jobs, spareparts) {
  const items = [];
  jobs.forEach((j) => {
    const sisa = (parseFloat(j.total) || 0) - (parseFloat(j.dibayar) || 0);
    const masuk = notifDaysAgo(j.date);
    if (j.status === "Selesai") {
      items.push({ key: `selesai:${j.id}`, type: "selesai", priority: 1,
        title: "Servis selesai, siap diambil",
        sub: `${j.device} milik ${j.owner} · Nota #${j.id}`,
        when: masuk, href: j.href });
    }
    const est = j.estimasi ? notifDaysAgo(j.estimasi) : null;
    if (est !== null && est > 0 &&
        !["Selesai", "Diambil", "Dibatalkan"].includes(j.status)) {
      items.push({ key: `estimasi:${j.id}`, type: "estimasi", priority: 2,
        title: "Estimasi selesai sudah lewat",
        sub: `${j.device} milik ${j.owner} · estimasi ${dashFmt(j.estimasi)}, status ${j.status}`,
        when: est, href: j.href });
    }
    if (j.status === "Menunggu" && masuk !== null && masuk >= 2) {
      items.push({ key: `menunggu:${j.id}`, type: "menunggu", priority: 3,
        title: `Menunggu ${masuk} hari belum dikerjakan`,
        sub: `${j.device} milik ${j.owner} · masuk ${dashFmt(j.date)}`,
        when: masuk, href: j.href });
    }
    if (sisa > 0 && j.status !== "Dibatalkan") {
      const final = ["Selesai", "Diambil"].includes(j.status);
      items.push({ key: `belum-lunas:${j.id}`, type: "belum-lunas",
        priority: final ? 4 : 6,
        title: `Belum lunas, sisa ${notifRupiah(sisa)}`,
        sub: `${j.device} milik ${j.owner} · Nota #${j.id} · ${j.status}`,
        when: masuk, href: j.href });
    }
  });
  spareparts.forEach((s) => {
    const stok = parseFloat(s.stok), minimum = parseFloat(s.minimum);
    if (Number.isFinite(stok) && Number.isFinite(minimum) && stok <= minimum) {
      items.push({ key: `stok:${s.id}`, type: "stok", priority: 5,
        title: stok === 0 ? "Stok sparepart habis" : "Stok sparepart menipis",
        sub: `${s.nama} · sisa ${stok} ${s.satuan || ""} (minimum ${minimum})`.trim(),
        when: null, href: s.href });
    }
  });
  return items
    .sort((a, b) => a.priority - b.priority ||
      (b.when ?? -1) - (a.when ?? -1))
    .slice(0, 20);
}

function initNotifications() {
  const btn = document.getElementById("notifBtn");
  const badge = document.getElementById("notifBadge");
  const sheet = document.getElementById("notifSheet");
  const backdrop = document.getElementById("notifBackdrop");
  const list = document.getElementById("notifList");
  const closeBtn = document.getElementById("notifClose");
  const markAll = document.getElementById("notifMarkAll");
  const sub = document.getElementById("notifSheetSub");
  const wrap = btn?.closest(".notif-wrap");
  if (!btn || !sheet || !backdrop || !list) return;
  const mobileQuery = window.matchMedia("(max-width: 860px)");
  const isMobile = () => mobileQuery.matches;

  let items = [];
  let loaded = false;
  let failed = false;
  const read = notifReadSet();

  const unread = () => items.filter((i) => !read.has(i.key)).length;
  const syncBadge = () => {
    const n = unread();
    badge.hidden = n === 0;
    badge.textContent = n > 99 ? "99+" : String(n);
    btn.setAttribute("aria-label",
      n ? `Notifikasi, ${n} belum dibaca` : "Notifikasi");
    if (markAll) markAll.hidden = n === 0;
    if (sub) sub.textContent = !loaded ? "Memuat…"
      : failed ? "Tidak bisa memuat data"
      : items.length ? `${items.length} hal perlu perhatianmu`
      : "Semua aman";
  };
  const render = () => {
    syncBadge();
    if (!loaded) {
      list.innerHTML = '<p class="notif-state">Memuat notifikasi…</p>';
      return;
    }
    if (failed) {
      list.innerHTML = `<p class="notif-state"><strong>Notifikasi tidak bisa dimuat</strong>
        Data servis tidak terjangkau dari sini. Coba buka lagi nanti.</p>`;
      return;
    }
    if (!items.length) {
      list.innerHTML = `<p class="notif-state"><strong>Tidak ada notifikasi</strong>
        Tidak ada servis atau stok yang perlu perhatian saat ini.</p>`;
      return;
    }
    list.innerHTML = items.map((i) => {
      const isRead = read.has(i.key);
      return `<a class="notif-item${isRead ? " is-read" : ""}" href="${escapeHtml(i.href)}">
        <span class="notif-icon notif-icon-${i.type}">
          <svg viewBox="0 0 24 24" aria-hidden="true">${NOTIF_ICONS[i.type] || ""}</svg>
        </span>
        <span class="notif-copy"><strong>${escapeHtml(i.title)}</strong>
          <small>${escapeHtml(i.sub)}</small></span>
        ${isRead ? "" : '<span class="notif-dot" aria-label="Belum dibaca"></span>'}
        <span class="notif-when">${escapeHtml(notifWhen(i.when))}</span>
      </a>`;
    }).join("");
  };
  const markShownRead = () => {
    let changed = false;
    items.forEach((i) => {
      if (!read.has(i.key)) { read.add(i.key); changed = true; }
    });
    if (changed) notifSaveRead(read);
  };

  const setOpen = (open, refocus = true) => {
    if (open) {
      window.__closeMenuSheet?.();
      document.querySelector(".profile-menu")?.removeAttribute("open");
    }
    sheet.hidden = !open;
    // Backdrop + kunci gulir hanya untuk sheet mobile; dropdown desktop
    // ditutup lewat klik di luar panel.
    backdrop.hidden = !(open && isMobile());
    btn.setAttribute("aria-expanded", String(open));
    document.body.classList.toggle("notif-open", open && isMobile());
    if (open) {
      render();
      // Membuka panel = yang tampil dianggap dibaca; badge hilang,
      // item tetap tampil redup selama kondisinya masih ada.
      markShownRead();
      syncBadge();
      closeBtn?.focus();
    } else if (refocus) {
      btn.focus();
    }
  };
  window.__closeNotifSheet = () => { if (!sheet.hidden) setOpen(false); };
  btn.addEventListener("click", () => setOpen(sheet.hidden));
  closeBtn?.addEventListener("click", () => setOpen(false));
  backdrop.addEventListener("click", () => setOpen(false));
  document.addEventListener("click", (e) => {
    // Klik di luar dropdown desktop menutup tanpa mencuri fokus dari
    // elemen yang diklik.
    if (!sheet.hidden && !isMobile() && wrap && !wrap.contains(e.target)) {
      setOpen(false, false);
    }
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !sheet.hidden) setOpen(false);
    trapSheetFocus(sheet, e);
  });
  // Melewati batas mobile/desktop saat panel terbuka: tutup dulu agar
  // bentuk panel (sheet vs dropdown) tidak tertukar di tengah jalan.
  mobileQuery.addEventListener?.("change", () => {
    if (!sheet.hidden) setOpen(false, false);
  });
  markAll?.addEventListener("click", () => {
    markShownRead();
    render();
  });

  render();
  (async () => {
    try {
      const fetchRows = async (url, selector) => {
        if (!url) return [];
        const res = await fetch(url, { headers: { Accept: "text/html" } });
        // Redirect ke login / tidak berhak: jangan bocorkan apa pun.
        if (!res.ok || /\/login/.test(new URL(res.url).pathname)) {
          throw new Error(res.status);
        }
        const doc = new DOMParser().parseFromString(await res.text(), "text/html");
        return [...doc.querySelectorAll(selector)].map((row) => ({ ...row.dataset }));
      };
      const [jobs, spareparts] = await Promise.all([
        fetchRows(btn.dataset.source, "[data-job]"),
        fetchRows(btn.dataset.sparepartSource, "[data-sparepart]")
          .catch(() => []),
      ]);
      items = buildNotifications(jobs, spareparts);
    } catch {
      failed = true;
    }
    loaded = true;
    render();
  })();
}

/* Dashboard ala Tasker: KPI, chart aktivitas, donut status, dan daftar
   pelanggan & proses servis, semuanya dari baris [data-job] halaman
   transaksi yang sudah ada. Tidak ada endpoint baru, tidak ada angka
   karangan: semua hitungan dari data asli. */
const DASH_STATUSES = [
  { name: "Menunggu", cls: "menunggu" },
  { name: "Diproses", cls: "diproses" },
  { name: "Menunggu Sparepart", cls: "sparepart" },
  { name: "Selesai", cls: "selesai" },
  { name: "Diambil", cls: "diambil" },
  { name: "Dibatalkan", cls: "dibatalkan" },
];
const DASH_STAGE = { "Menunggu": 1, "Diproses": 2, "Menunggu Sparepart": 2,
                     "Selesai": 3, "Diambil": 4, "Dibatalkan": 0 };

function dashDate(value) {
  const m = String(value || "").match(/^(\d{4})-(\d{2})-(\d{2})/);
  return m ? new Date(+m[1], +m[2] - 1, +m[3]) : null;
}
function dashKey(d) {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}
function dashFmt(value) {
  const d = dashDate(value);
  return d ? new Intl.DateTimeFormat("id-ID", { day: "numeric", month: "short", year: "numeric" }).format(d)
           : String(value || "-");
}
function dashInitials(name) {
  return String(name || "?").trim().split(/\s+/).slice(0, 2)
    .map((w) => w[0]?.toUpperCase() || "").join("") || "?";
}

/* Beranda mobile: sapaan sesuai jam lokal, hero nilai servis masuk
   bulan berjalan (total biaya transaksi yang masuk bulan ini, di luar
   yang dibatalkan) + jumlah sudah dibayarnya, dan kartu status.
   Semua dari baris transaksi asli, tanpa angka karangan. */
function renderDashMobile(jobs) {
  const greet = document.getElementById("mGreetingTime");
  if (greet) {
    const h = new Date().getHours();
    greet.textContent = h < 11 ? "Selamat pagi,"
      : h < 15 ? "Selamat siang,"
      : h < 19 ? "Selamat sore," : "Selamat malam,";
  }
  const count = (statuses) => jobs.filter((j) => statuses.includes(j.status)).length;
  const counts = {
    menunggu: count(["Menunggu"]),
    proses: count(["Diproses", "Menunggu Sparepart"]),
    selesai: count(["Selesai"]),
  };
  Object.entries(counts).forEach(([key, value]) => {
    const el = document.querySelector(`[data-m-count="${key}"]`);
    if (el) el.textContent = `${value} unit`;
  });
  const heroTotal = document.getElementById("mHeroTotal");
  const heroSub = document.getElementById("mHeroSub");
  if (!heroTotal || !heroSub) return;
  const now = new Date();
  const bulanIni = jobs.filter((j) => {
    const d = dashDate(j.date);
    return d && d.getFullYear() === now.getFullYear() &&
      d.getMonth() === now.getMonth() && j.status !== "Dibatalkan";
  });
  const rupiah = (n) => "Rp " + Math.round(n).toLocaleString("id-ID");
  const total = bulanIni.reduce((sum, j) => sum + (parseFloat(j.total) || 0), 0);
  const dibayar = bulanIni.reduce((sum, j) => sum + (parseFloat(j.dibayar) || 0), 0);
  heroTotal.textContent = rupiah(total);
  heroSub.textContent = bulanIni.length
    ? `${bulanIni.length} transaksi masuk · ${rupiah(dibayar)} sudah dibayar`
    : "Belum ada transaksi masuk bulan ini";
}

async function initDashboard() {
  const dash = document.getElementById("dash");
  if (!dash) return;
  renderDashMobile([]);
  try {
    const res = await fetch(dash.dataset.source, { headers: { Accept: "text/html" } });
    if (!res.ok) throw new Error(res.status);
    const doc = new DOMParser().parseFromString(await res.text(), "text/html");
    const jobs = [...doc.querySelectorAll("[data-job]")].map((row) => ({ ...row.dataset }));
    renderDashMobile(jobs);
    renderDashKpis(jobs);
    renderDashActivity(jobs);
    renderDashDonut(jobs);
    renderDashCustomers(jobs);
    renderDashWaiting(jobs);
  } catch {
    const msg = `<p class="dash-empty">Data servis tidak bisa dimuat di sini.
      <a href="${escapeHtml(dash.dataset.source)}">Buka halaman transaksi servis</a></p>`;
    ["dashActivity", "dashCustomers", "dashWaiting"].forEach((id) => {
      const el = document.getElementById(id);
      if (el) el.innerHTML = msg;
    });
    const legend = document.getElementById("dashLegend");
    if (legend) legend.innerHTML = `<li class="dash-empty">Status tidak bisa dimuat.</li>`;
    const heroSub = document.getElementById("mHeroSub");
    if (heroSub) heroSub.textContent = "Data servis tidak bisa dimuat di sini";
  }
}

function renderDashKpis(jobs) {
  const count = (statuses) => jobs.filter((j) => statuses.includes(j.status)).length;
  const values = {
    total: jobs.length,
    selesai: count(["Selesai"]),
    proses: count(["Diproses", "Menunggu Sparepart"]),
    menunggu: count(["Menunggu"]),
  };
  const notes = {
    total: "seluruh transaksi tercatat",
    selesai: "siap diambil pemiliknya",
    proses: "termasuk sparepart",
    menunggu: "belum dikerjakan",
  };
  Object.entries(values).forEach(([key, value]) => {
    const el = document.querySelector(`[data-kpi="${key}"]`);
    if (el) el.textContent = value;
    const note = document.querySelector(`[data-kpi-note="${key}"]`);
    if (note) note.textContent = jobs.length
      ? `${notes[key]} · ${Math.round((value / jobs.length) * 100)}% dari total`
      : notes[key];
  });

  // Mini strip 14 hari terakhir dari tanggal masuk asli, per kelompok KPI.
  const groups = {
    total: null,
    selesai: ["Selesai"],
    proses: ["Diproses", "Menunggu Sparepart"],
    menunggu: ["Menunggu"],
  };
  const days = dashLastDays(jobs, 14);
  Object.entries(groups).forEach(([key, statuses]) => {
    const strip = document.querySelector(`[data-strip="${key}"]`);
    if (!strip) return;
    const perDay = days.map((d) => jobs.filter((j) =>
      dashKey(dashDate(j.date) || new Date(0)) === dashKey(d) &&
      (!statuses || statuses.includes(j.status))).length);
    const max = Math.max(1, ...perDay);
    strip.innerHTML = perDay.map((n, i) =>
      `<i class="${n ? "on" : ""}${i === perDay.length - 1 && n ? " last" : ""}"
          style="height:${Math.max(18, Math.round((n / max) * 100))}%"></i>`).join("");
  });
}

/* 30/14 hari terakhir; bila semua transaksi lebih lama dari itu,
   jendela digeser berakhir di tanggal transaksi terbaru agar chart
   tidak kosong menyesatkan. Label rentang selalu ditampilkan. */
function dashLastDays(jobs, n) {
  const today = new Date(); today.setHours(0, 0, 0, 0);
  const dates = jobs.map((j) => dashDate(j.date)).filter(Boolean);
  let end = today;
  if (dates.length) {
    const latest = new Date(Math.max(...dates));
    const start = new Date(today); start.setDate(start.getDate() - (n - 1));
    if (latest < start) end = latest;
  }
  return Array.from({ length: n }, (_, i) => {
    const d = new Date(end); d.setDate(d.getDate() - (n - 1 - i)); return d;
  });
}

function renderDashActivity(jobs) {
  const box = document.getElementById("dashActivity");
  if (!box) return;
  const days = dashLastDays(jobs, 14);
  const range = document.getElementById("dashActivityRange");
  if (range) range.textContent = `${dashFmt(dashKey(days[0]))} – ${dashFmt(dashKey(days[13]))}`;
  const headRange = document.getElementById("dashRange");
  if (headRange) headRange.textContent = `${dashFmt(dashKey(days[0]))} – ${dashFmt(dashKey(days[13]))}`;
  if (!jobs.length) {
    box.innerHTML = '<p class="dash-empty">Belum ada transaksi, jadi belum ada aktivitas yang bisa digambar.</p>';
    return;
  }
  const perDay = days.map((d) => ({
    date: d,
    n: jobs.filter((j) => {
      const jd = dashDate(j.date);
      return jd && dashKey(jd) === dashKey(d);
    }).length,
  }));
  const max = Math.max(1, ...perDay.map((x) => x.n));
  const peakCount = perDay.filter((x) => x.n === max && x.n > 0).length;
  const lastNonZero = perDay.map((x, i) => (x.n > 0 ? i : -1)).filter((i) => i >= 0).pop();
  const fmtDay = new Intl.DateTimeFormat("id-ID", { day: "numeric", month: "short" });
  box.innerHTML = `
    <div class="dash-bars" role="img"
         aria-label="Grafik batang transaksi masuk per tanggal, terbanyak ${max} transaksi dalam sehari">
      ${perDay.map(({ date, n }, i) => `
        <span class="dash-bar-wrap" title="${fmtDay.format(date)}: ${n} transaksi masuk">
          <span class="dash-bar ${n > 0 && (i === lastNonZero || (n === max && peakCount === 1)) ? "peak" : n ? "on" : ""}"
                style="height:${n ? Math.max(8, Math.round((n / max) * 100)) : 3}%"></span>
        </span>`).join("")}
    </div>
    <div class="dash-chart-axis" aria-hidden="true">
      ${perDay.map(({ date }, i) => `<span>${i % 2 === 0 || i === 13 ? fmtDay.format(date) : ""}</span>`).join("")}
    </div>`;
}

function renderDashDonut(jobs) {
  const donut = document.getElementById("dashDonut");
  const legend = document.getElementById("dashLegend");
  const totalEl = document.getElementById("dashDonutTotal");
  if (!donut || !legend) return;
  const total = jobs.length;
  if (totalEl) totalEl.textContent = total;
  if (!total) {
    legend.innerHTML = '<li class="dash-empty">Belum ada transaksi.</li>';
    return;
  }
  const rows = DASH_STATUSES
    .map((s) => ({ ...s, n: jobs.filter((j) => j.status === s.name).length }))
    .filter((s) => s.n > 0);
  const r = 52, c = 2 * Math.PI * r;
  let offset = 0;
  const circles = rows.map((s) => {
    const frac = s.n / total;
    const seg = `<circle class="dash-seg dash-seg-${s.cls}" cx="64" cy="64" r="${r}" transform="rotate(-90 64 64)"
      stroke-dasharray="${Math.max(0, frac * c - 2)} ${c}"
      stroke-dashoffset="${-offset * c}"></circle>`;
    offset += frac;
    return seg;
  }).join("");
  donut.insertAdjacentHTML("afterbegin",
    `<svg viewBox="0 0 128 128" aria-hidden="true">
       <circle class="dash-seg-track" cx="64" cy="64" r="${r}" transform="rotate(-90 64 64)"></circle>${circles}
     </svg>`);
  legend.innerHTML = rows.map((s) => `
    <li><span class="dash-dot dash-dot-${s.cls}"></span>
        <span class="dash-legend-name">${escapeHtml(s.name)}</span>
        <strong>${s.n}</strong><span class="dash-legend-pct">${Math.round((s.n / total) * 100)}%</span></li>`).join("");
}

function renderDashCustomers(jobs) {
  const box = document.getElementById("dashCustomers");
  if (!box) return;
  if (!jobs.length) {
    box.innerHTML = '<p class="dash-empty">Belum ada pelanggan yang servis. Terima servis pertama untuk melihat prosesnya di sini.</p>';
    return;
  }
  const active = ["Menunggu", "Menunggu Sparepart", "Diproses", "Selesai"];
  const sorted = [...jobs].sort((a, b) => {
    const rank = (j) => (active.includes(j.status) ? 0 : 1);
    if (rank(a) !== rank(b)) return rank(a) - rank(b);
    return String(b.date).localeCompare(String(a.date)) || (+b.id - +a.id);
  }).slice(0, 7);
  const steps = ["Menunggu", "Diproses", "Selesai", "Diambil"];
  box.innerHTML = sorted.map((j) => {
    const stage = DASH_STAGE[j.status] ?? 0;
    const progress = j.status === "Dibatalkan"
      ? '<span class="dash-cancelled">Dibatalkan</span>'
      : `<span class="dash-steps dash-steps-status-${(DASH_STATUSES.find((s) => s.name === j.status) || {}).cls || "menunggu"}" data-stage="${stage}" aria-label="Tahap ${stage} dari 4: ${escapeHtml(j.status)}">
           ${steps.map((label, i) => `
             <span class="dash-step stage-${i} ${i < stage ? "done" : ""} ${i === stage - 1 ? "now" : ""}">
               <i></i><small>${label}</small>
             </span>`).join("")}
         </span>`;
    return `
    <a class="dash-customer" href="${escapeHtml(j.href)}">
      <span class="dash-avatar" aria-hidden="true">${escapeHtml(dashInitials(j.owner))}</span>
      <span class="dash-customer-main">
        <strong>${escapeHtml(j.owner)}</strong>
        <small>${escapeHtml(j.device)}${j.jenis ? ` · ${escapeHtml(j.jenis)}` : ""} · #${escapeHtml(j.id)}</small>
      </span>
      <span class="dash-customer-meta">
        <span>Teknisi: ${escapeHtml(j.teknisi)}</span>
        <small>Masuk ${escapeHtml(dashFmt(j.date))}${j.estimasi ? ` · estimasi ${escapeHtml(dashFmt(j.estimasi))}` : ""}</small>
      </span>
      <span class="dash-status dash-status-${(DASH_STATUSES.find((s) => s.name === j.status) || {}).cls || "menunggu"}">${escapeHtml(j.status)}</span>
      ${progress}
    </a>`;
  }).join("");
}

function renderDashWaiting(jobs) {
  const box = document.getElementById("dashWaiting");
  if (!box) return;
  const waiting = jobs.filter((j) => j.status === "Menunggu")
    .sort((a, b) => String(a.date).localeCompare(String(b.date))).slice(0, 3);
  if (!waiting.length) {
    box.innerHTML = '<p class="dash-empty">Tidak ada servis yang menunggu dikerjakan.</p>';
    return;
  }
  const today = new Date(); today.setHours(0, 0, 0, 0);
  box.innerHTML = `<ul class="dash-attention-list">${waiting.map((j) => {
    const d = dashDate(j.date);
    const days = d ? Math.max(0, Math.round((today - d) / 86400000)) : null;
    return `<li>
      <span><a href="${escapeHtml(j.href)}"><strong>${escapeHtml(j.owner)}</strong></a>
      <small>${escapeHtml(j.device)} · masuk ${escapeHtml(dashFmt(j.date))}</small></span>
      <span class="dash-attention-badge">${days === null ? "menunggu" : days === 0 ? "masuk hari ini" : `${days} hari menunggu`}</span>
    </li>`;
  }).join("")}</ul>`;
}

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[c]));
}

/* Menu profil: tutup saat klik di luar atau tekan Escape. */
document.addEventListener("click", (event) => {
  document.querySelectorAll(".profile-menu[open]").forEach((menu) => {
    if (!menu.contains(event.target)) menu.removeAttribute("open");
  });
});
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape") {
    document.querySelectorAll(".profile-menu[open]")
      .forEach((menu) => menu.removeAttribute("open"));
  }
});

/* ---------- Fase 1 Batch B: kasir, tanda tangan, pola kunci ---------- */

function formatRupiahJs(nilai) {
  return "Rp " + Math.round(Number(nilai) || 0)
    .toString().replace(/\B(?=(\d{3})+(?!\d))/g, ".");
}

/* Keranjang kasir: item dari daftar barang, jumlah bisa diubah,
   total dan kembalian dihitung langsung. Server tetap memvalidasi
   stok dan uang bayar, jadi angka di sini hanya bantuan tampilan. */
(function initKasir() {
  const form = document.getElementById("kasirForm");
  if (!form) return;
  const wadah = document.getElementById("kasirKeranjang");
  const kosong = document.getElementById("kasirKeranjangKosong");
  const totalEl = document.getElementById("kasirTotal");
  const bayarEl = document.getElementById("bayar");
  const kembalianEl = document.getElementById("kasirKembalian");
  const peringatan = document.getElementById("kasirPeringatan");
  const checkout = document.getElementById("kasirCheckout");
  const keranjang = new Map();

  function hitungTotal() {
    let total = 0;
    keranjang.forEach((item) => { total += item.harga * item.jumlah; });
    return total;
  }

  function render() {
    wadah.querySelectorAll(".kasir-item").forEach((el) => el.remove());
    kosong.hidden = keranjang.size > 0;
    keranjang.forEach((item, id) => {
      const baris = document.createElement("div");
      baris.className = "kasir-item";
      baris.innerHTML =
        '<div class="kasir-item-copy"><strong></strong><small></small></div>' +
        '<strong class="kasir-item-subtotal money"></strong>' +
        '<div class="kasir-item-kontrol">' +
        '<button type="button" class="kasir-qty-btn" data-aksi="kurang" aria-label="Kurangi jumlah">-</button>' +
        '<input type="number" class="form-control kasir-qty-input" name="jumlah" min="1" step="1" aria-label="Jumlah item">' +
        '<button type="button" class="kasir-qty-btn" data-aksi="tambah" aria-label="Tambah jumlah">+</button>' +
        '<input type="hidden" name="id_sparepart">' +
        '<button type="button" class="btn btn-sm btn-danger kasir-hapus">Hapus</button>' +
        "</div>";
      baris.querySelector(".kasir-item-copy strong").textContent = item.nama;
      baris.querySelector(".kasir-item-copy small").textContent =
        formatRupiahJs(item.harga) + " per " + (item.satuan || "item") +
        " · stok " + item.stok;
      baris.querySelector(".kasir-item-subtotal").textContent =
        formatRupiahJs(item.harga * item.jumlah);
      const input = baris.querySelector(".kasir-qty-input");
      input.value = item.jumlah;
      input.max = item.stok;
      baris.querySelector('input[name="id_sparepart"]').value = id;
      input.addEventListener("change", () => {
        let jumlah = parseInt(input.value, 10) || 1;
        jumlah = Math.max(1, Math.min(jumlah, item.stok));
        item.jumlah = jumlah;
        render();
      });
      baris.querySelector('[data-aksi="kurang"]').addEventListener("click", () => {
        if (item.jumlah > 1) item.jumlah -= 1;
        render();
      });
      baris.querySelector('[data-aksi="tambah"]').addEventListener("click", () => {
        if (item.jumlah < item.stok) item.jumlah += 1;
        render();
      });
      baris.querySelector(".kasir-hapus").addEventListener("click", () => {
        keranjang.delete(id);
        render();
      });
      wadah.appendChild(baris);
    });

    const total = hitungTotal();
    totalEl.textContent = formatRupiahJs(total);
    // Uang bayar mengikuti total selama kasir belum mengubahnya manual
    // ke angka yang lebih besar (mis. bayar tunai 100 ribu).
    if (document.activeElement !== bayarEl &&
        (Number(bayarEl.value) || 0) < total) {
      bayarEl.value = total;
    }
    const bayar = Number(bayarEl.value) || 0;
    kembalianEl.textContent = formatRupiahJs(Math.max(0, bayar - total));
    if (keranjang.size === 0) {
      peringatan.textContent = "Tambahkan barang dulu untuk mencatat penjualan.";
      checkout.disabled = true;
    } else if (bayar < total) {
      peringatan.textContent = "Uang bayar masih kurang " +
        formatRupiahJs(total - bayar) + " dari total belanja.";
      checkout.disabled = true;
    } else {
      peringatan.textContent = "";
      checkout.disabled = false;
    }
  }

  document.querySelectorAll(".kasir-tambah").forEach((btn) => {
    btn.addEventListener("click", () => {
      const id = btn.dataset.id;
      const ada = keranjang.get(id);
      if (ada) {
        if (ada.jumlah < ada.stok) ada.jumlah += 1;
      } else {
        keranjang.set(id, {
          nama: btn.dataset.nama,
          harga: Number(btn.dataset.harga) || 0,
          stok: Number(btn.dataset.stok) || 0,
          satuan: btn.dataset.satuan || "",
          jumlah: 1,
        });
      }
      render();
    });
  });
  bayarEl.addEventListener("input", render);

  const cari = document.getElementById("kasirCari");
  if (cari) {
    cari.addEventListener("input", () => {
      const kata = cari.value.trim().toLowerCase();
      let tampil = 0;
      document.querySelectorAll(".kasir-barang").forEach((el) => {
        const cocok = !kata || el.dataset.cari.includes(kata);
        el.hidden = !cocok;
        if (cocok) tampil += 1;
      });
      const kosongCari = document.getElementById("kasirBarangKosong");
      if (kosongCari) kosongCari.hidden = tampil > 0;
    });
  }
  render();
})();

/* Canvas tanda tangan pelanggan: gambar dengan jari/mouse, hasil PNG
   masuk input tersembunyi. Canvas putih supaya terbaca di tema gelap
   dan saat dicetak. */
(function initTandaTangan() {
  const canvas = document.getElementById("canvasTandaTangan");
  if (!canvas) return;
  const input = document.getElementById("tanda_tangan");
  const status = document.getElementById("statusTandaTangan");
  const ctx = canvas.getContext("2d");
  let menggambar = false;
  let adaGoresan = false;
  let terakhir = null;

  function bersihkan() {
    ctx.fillStyle = "#ffffff";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    adaGoresan = false;
    input.value = "";
    status.textContent = "Belum ada tanda tangan.";
  }
  function posisi(e) {
    const rect = canvas.getBoundingClientRect();
    return {
      x: (e.clientX - rect.left) * canvas.width / rect.width,
      y: (e.clientY - rect.top) * canvas.height / rect.height,
    };
  }
  function simpan() {
    if (!adaGoresan) return;
    input.value = canvas.toDataURL("image/png");
    status.textContent = "Tanda tangan tercatat. Hapus untuk menggambar ulang.";
  }
  canvas.addEventListener("pointerdown", (e) => {
    e.preventDefault();
    canvas.setPointerCapture(e.pointerId);
    menggambar = true;
    terakhir = posisi(e);
    ctx.strokeStyle = "#0f172a";
    ctx.lineWidth = 3;
    ctx.lineCap = "round";
    ctx.lineJoin = "round";
    ctx.beginPath();
    ctx.moveTo(terakhir.x, terakhir.y);
    ctx.lineTo(terakhir.x + 0.1, terakhir.y + 0.1);
    ctx.stroke();
    adaGoresan = true;
  });
  canvas.addEventListener("pointermove", (e) => {
    if (!menggambar) return;
    e.preventDefault();
    const titik = posisi(e);
    ctx.beginPath();
    ctx.moveTo(terakhir.x, terakhir.y);
    ctx.lineTo(titik.x, titik.y);
    ctx.stroke();
    terakhir = titik;
  });
  ["pointerup", "pointercancel"].forEach((nama) => {
    canvas.addEventListener(nama, () => {
      if (!menggambar) return;
      menggambar = false;
      simpan();
    });
  });
  document.getElementById("hapusTandaTangan")
    ?.addEventListener("click", bersihkan);
  bersihkan();
})();

/* Pola kunci 3x3: klik titik berurutan, nomor urut tampil di titik.
   Nilai tersembunyi "0,1,2,5" divalidasi ulang di server. */
(function initPolaKunci() {
  const grid = document.getElementById("polaGrid");
  if (!grid) return;
  const input = document.getElementById("pola_kunci");
  const status = document.getElementById("statusPolaKunci");
  const urutan = [];

  function render() {
    grid.querySelectorAll(".pola-titik").forEach((btn) => {
      const idx = urutan.indexOf(Number(btn.dataset.titik));
      btn.classList.toggle("aktif", idx >= 0);
      btn.setAttribute("aria-pressed", idx >= 0 ? "true" : "false");
      btn.querySelector("small")?.remove();
      if (idx >= 0) {
        const nomor = document.createElement("small");
        nomor.textContent = idx + 1;
        btn.appendChild(nomor);
      }
    });
    input.value = urutan.join(",");
    status.textContent = urutan.length === 0
      ? "Belum ada pola dicatat."
      : urutan.length < 4
        ? "Pola baru " + urutan.length + " titik, minimal 4 titik."
        : "Pola " + urutan.length + " titik tercatat.";
  }
  grid.querySelectorAll(".pola-titik").forEach((btn) => {
    btn.addEventListener("click", () => {
      const titik = Number(btn.dataset.titik);
      if (!urutan.includes(titik)) urutan.push(titik);
      render();
    });
  });
  document.getElementById("hapusPolaKunci")?.addEventListener("click", () => {
    urutan.length = 0;
    render();
  });
  render();
})();

/* Detail transaksi: salin link persetujuan dan tampilkan pola kunci
   hanya setelah tombol ditekan, supaya tidak selalu terbuka di layar. */
(function initDetailBatchB() {
  const salin = document.getElementById("salinLinkPersetujuan");
  if (salin) {
    salin.addEventListener("click", async () => {
      const input = document.getElementById("linkPersetujuan");
      const status = document.getElementById("statusSalinLink");
      try {
        await navigator.clipboard.writeText(input.value);
        status.textContent = "Tautan tersalin.";
      } catch (e) {
        input.select();
        status.textContent = "Salin manual tautan yang terpilih ini.";
      }
    });
  }
  const tampil = document.getElementById("tampilPolaKunci");
  if (tampil) {
    tampil.addEventListener("click", () => {
      const detail = document.getElementById("polaKunciDetail");
      const buka = detail.hidden;
      detail.hidden = !buka;
      tampil.setAttribute("aria-expanded", buka ? "true" : "false");
      tampil.textContent = buka
        ? "Sembunyikan Pola Kunci" : "Tampilkan Pola Kunci";
    });
  }
})();
