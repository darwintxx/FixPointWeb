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

  initQueueBoard();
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

async function initQueueBoard() {
  const board = document.getElementById("queueBoard");
  if (!board) return;

  const columns = [
    { title: "Menunggu", statuses: ["Menunggu"], color: "#d97706" },
    { title: "Diproses", statuses: ["Diproses", "Menunggu Sparepart"], color: "#2563eb" },
    { title: "Selesai", statuses: ["Selesai"], color: "#16a34a" },
  ];

  try {
    const res = await fetch(board.dataset.source, { headers: { Accept: "text/html" } });
    if (!res.ok) throw new Error(res.status);
    const doc = new DOMParser().parseFromString(await res.text(), "text/html");
    const jobs = [...doc.querySelectorAll("[data-job]")].map((row) => ({ ...row.dataset }));

    board.innerHTML = columns.map((col) => {
      const items = jobs.filter((j) => col.statuses.includes(j.status));
      const cards = items.length
        ? items.map((j) => `
          <a class="job" href="${j.href}">
            <span class="job-device">${escapeHtml(j.device)}</span>
            <span class="job-meta">${escapeHtml(j.owner)} · ${escapeHtml(j.teknisi)}</span>
            <span class="job-foot">
              <span class="mono">#${escapeHtml(j.id)} · ${escapeHtml(j.date)}</span>
              ${j.status === "Menunggu Sparepart" ? '<span class="pill pill-menunggu-sparepart">Menunggu Sparepart</span>' : ""}
            </span>
          </a>`).join("")
        : '<p class="board-empty">Tidak ada antrean.</p>';
      return `
        <section class="board-col">
          <header><span class="dot" style="background:${col.color}"></span>${col.title}
            <span class="board-count">${items.length}</span></header>
          ${cards}
        </section>`;
    }).join("");
  } catch {
    board.innerHTML = `
      <div class="board-loading">
        Antrean tidak bisa dimuat di sini.
        <a href="${board.dataset.source}">Buka halaman transaksi servis</a>
      </div>`;
  }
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
