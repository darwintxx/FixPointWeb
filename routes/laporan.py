from flask import Blueprint, render_template, request, send_file
from connection import get_connection
from datetime import date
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
                pl.nama AS nama_pelanggan,
                p.jenis_perangkat, p.merek, p.model,
                t.nama_teknisi,
                COALESCE(ds.total_sparepart, 0) AS total_sparepart,
                COALESCE(ts.biaya_jasa, 0) +
                    COALESCE(ds.total_sparepart, 0) AS total_biaya
            FROM transaksi_servis ts
            JOIN perangkat p ON ts.id_perangkat = p.id_perangkat
            JOIN pelanggan pl ON p.id_pelanggan = pl.id_pelanggan
            JOIN teknisi t ON ts.id_teknisi = t.id_teknisi
            LEFT JOIN (
                SELECT id_servis, SUM(subtotal) AS total_sparepart
                FROM detail_sparepart
                GROUP BY id_servis
            ) ds ON ts.id_servis = ds.id_servis
            {where_sql}
            ORDER BY ts.tanggal_masuk DESC, ts.id_servis DESC
        """, tuple(params))
        return cursor.fetchall()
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


def hitung_ringkasan(laporan):
    # Transaksi dibatalkan tidak menghasilkan pendapatan, jadi tidak
    # ikut dihitung dalam total biaya/nilai.
    aktif = [r for r in laporan if r["status_servis"] != "Dibatalkan"]
    return {
        "total_transaksi": len(laporan),
        "total_biaya_jasa": sum((r["biaya_jasa"] or 0) for r in aktif),
        "total_sparepart": sum((r["total_sparepart"] or 0) for r in aktif),
        "total_pendapatan": sum((r["total_biaya"] or 0) for r in aktif),
        "servis_selesai": sum(
            1 for r in laporan if r["status_servis"] in ("Selesai", "Diambil")
        ),
        "servis_berjalan": sum(
            1 for r in laporan
            if r["status_servis"] in ("Menunggu", "Diproses", "Menunggu Sparepart")
        )
    }


@laporan_bp.route("/laporan")
def index():
    try:
        tanggal_mulai, tanggal_akhir, status = ambil_filter()
        laporan = ambil_data_laporan(tanggal_mulai, tanggal_akhir, status)
        ringkasan = hitung_ringkasan(laporan)

        return render_template(
            "laporan/index.html",
            laporan=laporan,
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
        ringkasan = hitung_ringkasan(laporan)

        wb = Workbook()
        ws = wb.active
        ws.title = "Laporan Servis"
        ws.append(["LAPORAN SERVIS FIXPOINT"])
        ws.append([f"Periode: {tanggal_mulai or 'Semua'} s.d. {tanggal_akhir or 'Semua'}"])
        ws.append([f"Status: {status or 'Semua status'}"])
        ws.append([])
        ws.append([
            "ID Servis", "Tanggal Masuk", "Pelanggan", "Perangkat",
            "Teknisi", "Status", "Biaya Jasa", "Biaya Sparepart", "Total"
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
                float(row["biaya_jasa"] or 0), float(row["total_sparepart"] or 0),
                float(row["total_biaya"] or 0)
            ])

        ws.append([])
        ws.append(["Ringkasan"])
        ws.append(["Total transaksi", ringkasan["total_transaksi"]])
        ws.append(["Servis selesai/diambil", ringkasan["servis_selesai"]])
        ws.append(["Servis berjalan", ringkasan["servis_berjalan"]])
        ws.append(["Total biaya jasa", float(ringkasan["total_biaya_jasa"])])
        ws.append(["Total sparepart", float(ringkasan["total_sparepart"])])
        ws.append(["Total nilai transaksi", float(ringkasan["total_pendapatan"])])

        ws.merge_cells("A1:I1")
        ws["A1"].font = Font(bold=True, size=16, color="FFFFFF")
        ws["A1"].fill = PatternFill("solid", fgColor="243B53")
        ws["A1"].alignment = Alignment(horizontal="center")
        for cell in ws[5]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="334E68")
            cell.alignment = Alignment(horizontal="center")
        for row in ws.iter_rows(min_row=6, max_row=5 + len(laporan)):
            for cell in row:
                cell.border = Border(bottom=Side(style="thin", color="D9E2EC"))
                if cell.column >= 7:
                    cell.number_format = '"Rp" #,##0'

        widths = [12, 16, 24, 28, 22, 22, 18, 20, 18]
        for index, width in enumerate(widths, start=1):
            ws.column_dimensions[get_column_letter(index)].width = width
        ws.freeze_panes = "A6"
        ws.auto_filter.ref = f"A5:I{5 + len(laporan)}"

        output = BytesIO()
        wb.save(output)
        output.seek(0)
        return send_file(
            output,
            as_attachment=True,
            download_name="laporan_fixpoint.xlsx",
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )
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
        ringkasan = hitung_ringkasan(laporan)

        output = BytesIO()
        doc = SimpleDocTemplate(
            output, pagesize=landscape(A4),
            rightMargin=10 * mm, leftMargin=10 * mm,
            topMargin=10 * mm, bottomMargin=10 * mm
        )
        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            "ReportTitle", parent=styles["Title"],
            alignment=TA_CENTER, textColor=colors.HexColor("#243B53"),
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
            "Status", "Jasa", "Sparepart", "Total"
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
                f'{float(row["total_biaya"] or 0):,.0f}'
            ])

        table = Table(
            data,
            repeatRows=1,
            colWidths=[12*mm, 22*mm, 35*mm, 42*mm, 32*mm, 27*mm, 22*mm, 25*mm, 25*mm]
        )
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#334E68")),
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

        summary_data = [
            ["Total transaksi", str(ringkasan["total_transaksi"]),
             "Servis selesai/diambil", str(ringkasan["servis_selesai"])],
            ["Servis berjalan", str(ringkasan["servis_berjalan"]),
             "Total biaya jasa", f'Rp {float(ringkasan["total_biaya_jasa"]):,.0f}'],
            ["Total sparepart", f'Rp {float(ringkasan["total_sparepart"]):,.0f}',
             "Total nilai transaksi", f'Rp {float(ringkasan["total_pendapatan"]):,.0f}']
        ]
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

        return send_file(
            output,
            as_attachment=True,
            download_name="laporan_fixpoint.pdf",
            mimetype="application/pdf"
        )
    except ImportError:
        return "Library reportlab belum terpasang. Jalankan: py -m pip install reportlab", 500
    except (ValueError, ConnectionError) as error:
        return str(error), 400 if isinstance(error, ValueError) else 500
    except Exception as error:
        print(f"Gagal mengekspor PDF: {error}")
        return "Gagal mengekspor PDF. Coba lagi sebentar lagi.", 500
