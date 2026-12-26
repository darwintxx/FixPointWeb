"use strict";
/* FixPoint UI — hanya lapisan tampilan.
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
      const btn = form.querySelector('button[type="submit"], button:not([type])');
      if (btn && !btn.disabled) {
        btn.disabled = true;
        btn.dataset.labelAsli = btn.textContent;
        btn.textContent = "Memproses…";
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

  initDashboard();
});

// Tombol tema di topbar: pilihan disimpan, kunjungan pertama ikut sistem
// (tema awal diterapkan skrip kecil di <head> base.html).
function initThemeToggle() {
  const btn = document.getElementById("themeToggle");
  if (!btn) return;
  const sync = () => {
    const dark = document.documentElement.dataset.theme === "dark";
    btn.setAttribute("aria-pressed", String(dark));
    btn.title = dark ? "Ganti ke tema terang" : "Ganti ke tema gelap";
  };
  sync();
  btn.addEventListener("click", () => {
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
  });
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

async function initDashboard() {
  const dash = document.getElementById("dash");
  if (!dash) return;
  try {
    const res = await fetch(dash.dataset.source, { headers: { Accept: "text/html" } });
    if (!res.ok) throw new Error(res.status);
    const doc = new DOMParser().parseFromString(await res.text(), "text/html");
    const jobs = [...doc.querySelectorAll("[data-job]")].map((row) => ({ ...row.dataset }));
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
