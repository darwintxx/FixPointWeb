from flask import Blueprint, render_template, request, send_file
from connection import get_connection
from datetime import date
from decimal import Decimal
from io import BytesIO

laporan_bp = Blueprint("laporan", __name__)

STATUS_SERVIS = [
    "Menunggu", "Diproses", "Menunggu Sparepart",
    "Selesai", "Diambil", "Dibatalkan"
]


def ambil_filter():
    tanggal_mulai = request.args.get("tanggal_mulai", "").strip()
    tanggal_akhir = request.args.get("tanggal_akhir", "").strip()
    status = request.args.get("status", "").strip()

    try:
        if tanggal_mulai:
            date.fromisoformat(tanggal_mulai)
        if tanggal_akhir:
            date.fromisoformat(tanggal_akhir)
        if tanggal_mulai and tanggal_akhir and tanggal_mulai > tanggal_akhir:
            raise ValueError()
    except ValueError:
        raise ValueError("Rentang tanggal tidak valid.")

    if status and status not in STATUS_SERVIS:
        raise ValueError("Status servis tidak valid.")

    return tanggal_mulai, tanggal_akhir, status


def ambil_data_laporan(tanggal_mulai, tanggal_akhir, status):
    conn = get_connection()
    if conn is None:
        raise ConnectionError("Koneksi database gagal!")

    cursor = None
    try:
        cursor = conn.cursor(dictionary=True)
        conditions = []
        params = []

        if tanggal_mulai:
            conditions.append("ts.tanggal_masuk >= %s")
            params.append(tanggal_mulai)
        if tanggal_akhir:
            conditions.append("ts.tanggal_masuk <= %s")
            params.append(tanggal_akhir)
        if status:
            conditions.append("ts.status_servis = %s")
            params.append(status)

        where_sql = ("WHERE " + " AND ".join(conditions)) if conditions else ""

        cursor.execute(f"""
            SELECT
                ts.id_servis, ts.tanggal_masuk, ts.estimasi_selesai,
                ts.tanggal_selesai, ts.status_servis, ts.biaya_jasa,
                ts.id_teknisi,
                ts.komisi_persen_snapshot, ts.komisi_nominal_snapshot,
                COALESCE(ts.komisi_teknisi_snapshot, ts.id_teknisi)
                    AS id_teknisi_komisi,
                pl.nama AS nama_pelanggan,
                p.jenis_perangkat, p.merek, p.model,
                t.nama_teknisi,
                COALESCE(tk.nama_teknisi, t.nama_teknisi)
                    AS nama_teknisi_komisi,
                COALESCE(ds.total_sparepart, 0) AS total_sparepart,
                COALESCE(ds.total_modal, 0) AS modal_sparepart,
                COALESCE(ts.biaya_jasa, 0) +
                    COALESCE(ds.total_sparepart, 0) AS total_biaya
            FROM transaksi_servis ts
            JOIN perangkat p ON ts.id_perangkat = p.id_perangkat
            JOIN pelanggan pl ON p.id_pelanggan = pl.id_pelanggan
            JOIN teknisi t ON ts.id_teknisi = t.id_teknisi
            LEFT JOIN teknisi tk
                ON tk.id_teknisi = ts.komisi_teknisi_snapshot
            LEFT JOIN (
                SELECT id_servis, SUM(subtotal) AS total_sparepart,
                       SUM(jumlah * COALESCE(harga_beli_satuan, 0))
                           AS total_modal
                FROM detail_sparepart
                GROUP BY id_servis
            ) ds ON ts.id_servis = ds.id_servis
            {where_sql}
            ORDER BY ts.tanggal_masuk DESC, ts.id_servis DESC
        """, tuple(params))
        baris_baris = cursor.fetchall()
        for baris in baris_baris:
            jasa = Decimal(str(baris["biaya_jasa"] or 0))
            sparepart = Decimal(str(baris["total_sparepart"] or 0))
            modal = Decimal(str(baris["modal_sparepart"] or 0))
            omzet = jasa + sparepart
            # Laba kotor: seluruh biaya jasa ditambah margin sparepart.
            laba = jasa + (sparepart - modal)
            baris["margin_sparepart"] = sparepart - modal
            baris["laba_kotor"] = laba
            baris["margin_persen"] = (
                float(laba / omzet * 100) if omzet > 0 else 0.0)
            # Komisi hanya berlaku untuk pekerjaan yang tuntas.
            baris["komisi"] = (
                Decimal(str(baris["komisi_nominal_snapshot"] or 0))
                if baris["status_servis"] in ("Selesai", "Diambil")
                else Decimal("0"))
        return baris_baris
    finally:
        if cursor is not None:
            cursor.close()
        conn.close()


def ambil_data_penjualan(tanggal_mulai, tanggal_akhir, status):
    """Penjualan kasir pada rentang tanggal yang sama.

    Penjualan tidak punya status servis, jadi hanya ikut bila filter
    status kosong. Bila admin memfilter status servis tertentu,
    ringkasan murni servis supaya angkanya tidak tercampur.
    """
    if status:
        return []
    conn = get_connection()
    if conn is None:
        raise ConnectionError("Koneksi database gagal!")
    cursor = None
    try:
        cursor = conn.cursor(dictionary=True)
        conditions = []
        params = []
        if tanggal_mulai:
            conditions.append("DATE(p.waktu) >= %s")
            params.append(tanggal_mulai)
        if tanggal_akhir:
            conditions.append("DATE(p.waktu) <= %s")
            params.append(tanggal_akhir)
        where_sql = ("WHERE " + " AND ".join(conditions)) \
            if conditions else ""
        cursor.execute(f"""
            SELECT p.id_penjualan, p.waktu, p.nama_pembeli, p.metode,
                   p.dibuat_oleh, p.total,
                   COALESCE(dp.total_modal, 0) AS modal,
                   COALESCE(dp.total_item, 0) AS total_item
            FROM penjualan p
            LEFT JOIN (
                SELECT id_penjualan,
                       SUM(jumlah * harga_beli_satuan) AS total_modal,
                       SUM(jumlah) AS total_item
                FROM detail_penjualan
                GROUP BY id_penjualan
            ) dp ON dp.id_penjualan = p.id_penjualan
            {where_sql}
            ORDER BY p.waktu DESC, p.id_penjualan DESC
        """, tuple(params))
        baris_baris = cursor.fetchall()
        for baris in baris_baris:
            total = Decimal(str(baris["total"] or 0))
            modal = Decimal(str(baris["modal"] or 0))
            baris["laba"] = total - modal
        return baris_baris
    finally:
        if cursor is not None:
            cursor.close()
        conn.close()


def _aman_excel(nilai):
    """Cegah formula injection: teks yang diawali = + - @ dianggap
    rumus oleh Excel, jadi beri awalan apostrof."""
    teks = "" if nilai is None else str(nilai)
    if teks[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + teks
    return teks


def hitung_ringkasan(laporan, penjualan=None):
    # Transaksi dibatalkan tidak menghasilkan pendapatan, jadi tidak
    # ikut dihitung dalam omzet, modal, laba, maupun komisi.
    aktif = [r for r in laporan if r["status_servis"] != "Dibatalkan"]

    def total(kunci, baris_baris=aktif):
        return sum((Decimal(str(r[kunci] or 0)) for r in baris_baris),
                   Decimal("0"))

    # Subtotal servis dan penjualan dipisah supaya jelas sumbernya;
    # total omzet/laba adalah gabungan keduanya. Komisi teknisi
    # hanya dari servis, penjualan kasir tidak kena komisi.
    omzet_servis = total("total_biaya")
    laba_servis = total("laba_kotor")
    penjualan = penjualan or []
    omzet_penjualan = sum(
        (Decimal(str(r["total"] or 0)) for r in penjualan), Decimal("0"))
    modal_penjualan = sum(
        (Decimal(str(r["modal"] or 0)) for r in penjualan), Decimal("0"))
    laba_penjualan = omzet_penjualan - modal_penjualan
    omzet = omzet_servis + omzet_penjualan
    laba_kotor = laba_servis + laba_penjualan
    total_komisi = total("komisi")
    return {
        "omzet_servis": omzet_servis,
        "laba_servis": laba_servis,
        "jumlah_penjualan": len(penjualan),
        "omzet_penjualan": omzet_penjualan,
        "modal_penjualan": modal_penjualan,
        "laba_penjualan": laba_penjualan,
        "total_transaksi": len(laporan),
        "total_biaya_jasa": total("biaya_jasa"),
        "total_sparepart": total("total_sparepart"),
        "total_pendapatan": omzet,
        "total_omzet": omzet,
        "total_modal_sparepart": total("modal_sparepart"),
        "total_margin_sparepart": total("margin_sparepart"),
        "total_laba_kotor": laba_kotor,
        "margin_persen": float(laba_kotor / omzet * 100) if omzet > 0
        else 0.0,
        "total_komisi": total_komisi,
        "total_laba_setelah_komisi": laba_kotor - total_komisi,
        "servis_selesai": sum(
            1 for r in laporan if r["status_servis"] in ("Selesai", "Diambil")
        ),
        "servis_berjalan": sum(
            1 for r in laporan
            if r["status_servis"] in ("Menunggu", "Diproses", "Menunggu Sparepart")
        )
    }


def _label_persen(nilai):
    teks = f"{float(nilai or 0):g}".replace(".", ",")
    return f"{teks}%"


def rekap_komisi(laporan):
    """Rekap komisi per teknisi untuk transaksi Selesai/Diambil.

    Mengikuti filter laporan yang sedang aktif. Persen dan nominal
    memakai snapshot transaksi, jadi riwayat tidak berubah saat persen
    teknisi diubah. Bila dalam satu periode persennya pernah berbeda,
    labelnya "Bervariasi" dan nominal tetap dari snapshot masing-masing.
    """
    kelompok = {}
    for baris in laporan:
        if baris["status_servis"] not in ("Selesai", "Diambil"):
            continue
        kunci = baris["id_teknisi_komisi"]
        grup = kelompok.setdefault(kunci, {
            "id_teknisi": kunci,
            "nama_teknisi": baris["nama_teknisi_komisi"],
            "jumlah_transaksi": 0,
            "total_biaya_jasa": Decimal("0"),
            "total_komisi": Decimal("0"),
            "persen_set": set(),
        })
        grup["jumlah_transaksi"] += 1
        grup["total_biaya_jasa"] += Decimal(str(baris["biaya_jasa"] or 0))
        grup["total_komisi"] += baris["komisi"]
        grup["persen_set"].add(
            float(baris["komisi_persen_snapshot"] or 0))
    hasil = []
    for grup in kelompok.values():
        persen = sorted(grup.pop("persen_set"))
        grup["persen_label"] = (
            _label_persen(persen[0]) if len(persen) == 1 else "Bervariasi")
        hasil.append(grup)
    hasil.sort(key=lambda g: (-g["total_komisi"], g["nama_teknisi"] or ""))
    return hasil


@laporan_bp.route("/laporan")
def index():
    try:
        tanggal_mulai, tanggal_akhir, status = ambil_filter()
        laporan = ambil_data_laporan(tanggal_mulai, tanggal_akhir, status)
        penjualan = ambil_data_penjualan(
            tanggal_mulai, tanggal_akhir, status)
        ringkasan = hitung_ringkasan(laporan, penjualan)

        return render_template(
            "laporan/index.html",
            laporan=laporan,
            penjualan=penjualan,
            rekap_komisi=rekap_komisi(laporan),
            status_servis=STATUS_SERVIS,
            tanggal_mulai=tanggal_mulai,
            tanggal_akhir=tanggal_akhir,
            status=status,
            **ringkasan
        )
    except (ValueError, ConnectionError) as error:
        return str(error), 400 if isinstance(error, ValueError) else 500
    except Exception as error:
        print(f"Gagal membuat laporan: {error}")
        return "Terjadi kesalahan saat membuat laporan. Periksa koneksi database.", 500


@laporan_bp.route("/laporan/export/excel")
def export_excel():
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
        from openpyxl.utils import get_column_letter

        tanggal_mulai, tanggal_akhir, status = ambil_filter()
        laporan = ambil_data_laporan(tanggal_mulai, tanggal_akhir, status)
        penjualan = ambil_data_penjualan(
            tanggal_mulai, tanggal_akhir, status)
        ringkasan = hitung_ringkasan(laporan, penjualan)

        wb = Workbook()
        ws = wb.active
        ws.title = "Laporan Servis"
        ws.append(["LAPORAN SERVIS FIXPOINT"])
        ws.append([f"Periode: {tanggal_mulai or 'Semua'} s.d. {tanggal_akhir or 'Semua'}"])
        ws.append([f"Status: {status or 'Semua status'}"])
        ws.append([])
        ws.append([
            "ID Servis", "Tanggal Masuk", "Pelanggan", "Perangkat",
            "Teknisi", "Status", "Biaya Jasa", "Biaya Sparepart",
            "Modal Sparepart", "Laba Kotor", "Margin %",
            "Komisi Teknisi", "Total"
        ])

        for row in laporan:
            perangkat = " ".join(filter(None, [
                row["jenis_perangkat"], row["merek"], row["model"]
            ]))
            ws.append([
                row["id_servis"], str(row["tanggal_masuk"]),
                _aman_excel(row["nama_pelanggan"]),
                _aman_excel(perangkat), _aman_excel(row["nama_teknisi"]),
                row["status_servis"],
                float(row["biaya_jasa"] or 0),
                float(row["total_sparepart"] or 0),
                float(row["modal_sparepart"] or 0),
                float(row["laba_kotor"] or 0),
                round(row["margin_persen"], 1),
                float(row["komisi"] or 0),
                float(row["total_biaya"] or 0)
            ])

        ws.append([])
        ws.append(["Ringkasan"])
        ws.append(["Total transaksi", ringkasan["total_transaksi"]])
        ws.append(["Servis selesai/diambil", ringkasan["servis_selesai"]])
        ws.append(["Servis berjalan", ringkasan["servis_berjalan"]])
        ws.append(["Total biaya jasa", float(ringkasan["total_biaya_jasa"])])
        ws.append(["Total sparepart", float(ringkasan["total_sparepart"])])
        ws.append(["Omzet servis", float(ringkasan["omzet_servis"])])
        ws.append(["Omzet penjualan kasir",
                   float(ringkasan["omzet_penjualan"])])
        ws.append(["Jumlah penjualan kasir",
                   ringkasan["jumlah_penjualan"]])
        ws.append(["Modal penjualan kasir",
                   float(ringkasan["modal_penjualan"])])
        ws.append(["Laba penjualan kasir",
                   float(ringkasan["laba_penjualan"])])
        ws.append(["Omzet", float(ringkasan["total_omzet"])])
        ws.append(["Modal sparepart",
                   float(ringkasan["total_modal_sparepart"])])
        ws.append(["Margin sparepart",
                   float(ringkasan["total_margin_sparepart"])])
        ws.append(["Laba kotor servis", float(ringkasan["laba_servis"])])
        ws.append(["Laba kotor", float(ringkasan["total_laba_kotor"])])
        ws.append(["Margin laba kotor %",
                   round(ringkasan["margin_persen"], 1)])
        ws.append(["Komisi teknisi", float(ringkasan["total_komisi"])])
        ws.append(["Laba setelah komisi",
                   float(ringkasan["total_laba_setelah_komisi"])])
        ws.append(["Catatan: transaksi Dibatalkan tidak dihitung dalam "
                   "omzet, modal, laba, dan komisi. Harga beli sparepart "
                   "dikunci saat sparepart dipakai. Komisi dikunci saat "
                   "pertama kali Selesai/Diambil. Penjualan kasir "
                   "mengikuti rentang tanggal dan hanya ikut bila "
                   "filter status kosong; komisi teknisi tidak "
                   "berlaku untuk penjualan kasir."])

        ws.append([])
        ws.append(["Penjualan kasir (aksesoris/sparepart langsung)"])
        ws.append(["ID Penjualan", "Waktu", "Pembeli", "Metode",
                   "Item", "Modal", "Laba", "Total"])
        for row in penjualan:
            ws.append([
                row["id_penjualan"], str(row["waktu"] or ""),
                _aman_excel(row["nama_pembeli"] or "Pembeli umum"),
                row["metode"], int(row["total_item"] or 0),
                float(row["modal"] or 0), float(row["laba"] or 0),
                float(row["total"] or 0),
            ])
        if not penjualan:
            ws.append(["Tidak ada penjualan kasir pada filter ini."])

        ws.merge_cells("A1:M1")
        ws["A1"].font = Font(bold=True, size=16, color="FFFFFF")
        ws["A1"].fill = PatternFill("solid", fgColor="0F172A")
        ws["A1"].alignment = Alignment(horizontal="center")
        for cell in ws[5]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="0369A1")
            cell.alignment = Alignment(horizontal="center")
        for row in ws.iter_rows(min_row=6, max_row=5 + len(laporan)):
            for cell in row:
                cell.border = Border(bottom=Side(style="thin", color="D9E2EC"))
                if cell.column >= 7:
                    cell.number_format = '"Rp" #,##0'
                if cell.column == 11:
                    cell.number_format = '0.0"%"'

        widths = [12, 16, 24, 28, 22, 22, 18, 20, 20, 18, 12, 18, 18]
        for index, width in enumerate(widths, start=1):
            ws.column_dimensions[get_column_letter(index)].width = width
        ws.freeze_panes = "A6"
        ws.auto_filter.ref = f"A5:M{5 + len(laporan)}"

        # Sheet kedua: rekap komisi per teknisi pada filter yang sama.
        wk = wb.create_sheet("Komisi Teknisi")
        wk.append(["REKAP KOMISI TEKNISI FIXPOINT"])
        wk.append([f"Periode: {tanggal_mulai or 'Semua'} s.d. "
                   f"{tanggal_akhir or 'Semua'}"])
        wk.append(["Komisi dihitung dari biaya jasa transaksi "
                   "Selesai/Diambil. Persen dan nominal dikunci saat "
                   "pertama kali selesai, jadi mengubah persen teknisi "
                   "tidak mengubah riwayat."])
        wk.append([])
        wk.append(["Teknisi", "Transaksi Selesai/Diambil",
                   "Persen Komisi", "Total Biaya Jasa", "Total Komisi"])
        rekap = rekap_komisi(laporan)
        for grup in rekap:
            wk.append([
                _aman_excel(grup["nama_teknisi"]),
                grup["jumlah_transaksi"],
                grup["persen_label"],
                float(grup["total_biaya_jasa"]),
                float(grup["total_komisi"]),
            ])
        if not rekap:
            wk.append(["Belum ada transaksi Selesai/Diambil pada "
                       "filter ini."])
        wk.append([])
        wk.append(["Total komisi", "", "",
                   float(sum((g["total_biaya_jasa"] for g in rekap),
                             Decimal("0"))),
                   float(ringkasan["total_komisi"])])
        wk.merge_cells("A1:E1")
        wk["A1"].font = Font(bold=True, size=16, color="FFFFFF")
        wk["A1"].fill = PatternFill("solid", fgColor="0F172A")
        wk["A1"].alignment = Alignment(horizontal="center")
        for cell in wk[5]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="0369A1")
            cell.alignment = Alignment(horizontal="center")
        for row in wk.iter_rows(min_row=6, max_row=5 + len(rekap)):
            for cell in row:
                cell.border = Border(
                    bottom=Side(style="thin", color="D9E2EC"))
                if cell.column >= 4:
                    cell.number_format = '"Rp" #,##0'
        for index, width in enumerate([26, 28, 16, 20, 20], start=1):
            wk.column_dimensions[get_column_letter(index)].width = width
        wk.freeze_panes = "A6"

        output = BytesIO()
        wb.save(output)
        output.seek(0)
        respons = send_file(
            output,
            as_attachment=True,
            download_name="laporan_fixpoint.xlsx",
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )
        # Laporan keuangan: jangan tersimpan di cache browser/proxy.
        respons.headers["Cache-Control"] = "private, no-store"
        return respons
    except ImportError:
        return "Library openpyxl belum terpasang. Jalankan: py -m pip install openpyxl", 500
    except (ValueError, ConnectionError) as error:
        return str(error), 400 if isinstance(error, ValueError) else 500
    except Exception as error:
        print(f"Gagal mengekspor Excel: {error}")
        return "Gagal mengekspor Excel. Coba lagi sebentar lagi.", 500


@laporan_bp.route("/laporan/export/pdf")
def export_pdf():
    try:
        from reportlab.lib import colors
        from reportlab.lib.enums import TA_CENTER, TA_LEFT
        from reportlab.lib.pagesizes import landscape, A4
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import mm
        from reportlab.platypus import (
            SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
        )
        from xml.sax.saxutils import escape

        tanggal_mulai, tanggal_akhir, status = ambil_filter()
        laporan = ambil_data_laporan(tanggal_mulai, tanggal_akhir, status)
        penjualan = ambil_data_penjualan(
            tanggal_mulai, tanggal_akhir, status)
        ringkasan = hitung_ringkasan(laporan, penjualan)

        output = BytesIO()
        doc = SimpleDocTemplate(
            output, pagesize=landscape(A4),
            rightMargin=10 * mm, leftMargin=10 * mm,
            topMargin=10 * mm, bottomMargin=10 * mm
        )
        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            "ReportTitle", parent=styles["Title"],
            alignment=TA_CENTER, textColor=colors.HexColor("#0F172A"),
            fontSize=16, spaceAfter=5
        )
        small_style = ParagraphStyle(
            "SmallCell", parent=styles["BodyText"],
            fontSize=7, leading=9, alignment=TA_LEFT
        )

        story = [
            Paragraph("LAPORAN SERVIS FIXPOINT", title_style),
            Paragraph(
                f"Periode: {escape(tanggal_mulai or 'Semua')} s.d. "
                f"{escape(tanggal_akhir or 'Semua')} | "
                f"Status: {escape(status or 'Semua status')}",
                styles["Normal"]
            ),
            Spacer(1, 5 * mm)
        ]

        data = [[
            "ID", "Tanggal", "Pelanggan", "Perangkat", "Teknisi",
            "Status", "Jasa", "Sparepart", "Modal", "Laba Kotor",
            "Komisi", "Total"
        ]]
        for row in laporan:
            perangkat = " ".join(filter(None, [
                row["jenis_perangkat"], row["merek"], row["model"]
            ]))
            data.append([
                str(row["id_servis"]),
                str(row["tanggal_masuk"]),
                Paragraph(escape(str(row["nama_pelanggan"] or "")), small_style),
                Paragraph(escape(perangkat), small_style),
                Paragraph(escape(str(row["nama_teknisi"] or "")), small_style),
                Paragraph(escape(str(row["status_servis"] or "")), small_style),
                f'{float(row["biaya_jasa"] or 0):,.0f}',
                f'{float(row["total_sparepart"] or 0):,.0f}',
                f'{float(row["modal_sparepart"] or 0):,.0f}',
                f'{float(row["laba_kotor"] or 0):,.0f}',
                f'{float(row["komisi"] or 0):,.0f}',
                f'{float(row["total_biaya"] or 0):,.0f}'
            ])

        table = Table(
            data,
            repeatRows=1,
            colWidths=[10*mm, 20*mm, 30*mm, 36*mm, 28*mm, 24*mm, 20*mm,
                       22*mm, 20*mm, 22*mm, 18*mm, 22*mm]
        )
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0369A1")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 7),
            ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#BCCCDC")),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1),
             [colors.white, colors.HexColor("#F0F4F8")]),
            ("ALIGN", (6, 1), (-1, -1), "RIGHT"),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5)
        ]))
        story.append(table)
        story.append(Spacer(1, 5 * mm))
        story.append(Paragraph("<b>Ringkasan</b>", styles["Heading2"]))

        def rp(kunci):
            return f'Rp {float(ringkasan[kunci]):,.0f}'.replace(",", ".")

        summary_data = [
            ["Total transaksi", str(ringkasan["total_transaksi"]),
             "Servis selesai/diambil", str(ringkasan["servis_selesai"])],
            ["Servis berjalan", str(ringkasan["servis_berjalan"]),
             "Omzet gabungan", rp("total_omzet")],
            ["Omzet servis", rp("omzet_servis"),
             "Omzet penjualan kasir", rp("omzet_penjualan")],
            ["Laba servis", rp("laba_servis"),
             "Laba penjualan kasir", rp("laba_penjualan")],
            ["Total biaya jasa", rp("total_biaya_jasa"),
             "Total sparepart", rp("total_sparepart")],
            ["Modal sparepart", rp("total_modal_sparepart"),
             "Margin sparepart", rp("total_margin_sparepart")],
            ["Laba kotor", rp("total_laba_kotor"),
             "Margin laba kotor",
             f'{ringkasan["margin_persen"]:.1f}%'.replace(".", ",")],
            ["Komisi teknisi", rp("total_komisi"),
             "Laba setelah komisi", rp("total_laba_setelah_komisi")],
        ]
        for grup in rekap_komisi(laporan):
            summary_data.append([
                f'Komisi {grup["nama_teknisi"]}',
                f'{grup["jumlah_transaksi"]} transaksi, '
                f'{grup["persen_label"]}',
                "Total komisi",
                f'Rp {float(grup["total_komisi"]):,.0f}'.replace(",", "."),
            ])
        summary = Table(summary_data, colWidths=[45*mm, 45*mm, 50*mm, 55*mm])
        summary.setStyle(TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#BCCCDC")),
            ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#F0F4F8")),
            ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#F0F4F8")),
            ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
            ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("PADDING", (0, 0), (-1, -1), 6)
        ]))
        story.append(summary)
        doc.build(story)
        output.seek(0)

        respons = send_file(
            output,
            as_attachment=True,
            download_name="laporan_fixpoint.pdf",
            mimetype="application/pdf"
        )
        respons.headers["Cache-Control"] = "private, no-store"
        return respons
    except ImportError:
        return "Library reportlab belum terpasang. Jalankan: py -m pip install reportlab", 500
    except (ValueError, ConnectionError) as error:
        return str(error), 400 if isinstance(error, ValueError) else 500
    except Exception as error:
        print(f"Gagal mengekspor PDF: {error}")
        return "Gagal mengekspor PDF. Coba lagi sebentar lagi.", 500
