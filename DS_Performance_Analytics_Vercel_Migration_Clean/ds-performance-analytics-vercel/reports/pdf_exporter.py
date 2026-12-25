"""Branded institutional PDF report generator using ReportLab."""

from datetime import datetime
from io import BytesIO
from typing import Any

import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def generate_institutional_pdf_report(
    *,
    title: str,
    subtitle: str,
    summary_items: list[tuple[str, str]],
    df: pd.DataFrame,
    landscape_mode: bool = True,
) -> bytes:
    """Build a branded APSIT CSE (Data Science) PDF report from summary KPIs and a DataFrame."""
    buf = BytesIO()
    page_size = landscape(A4) if landscape_mode else A4
    doc = SimpleDocTemplate(
        buf,
        pagesize=page_size,
        leftMargin=14 * mm,
        rightMargin=14 * mm,
        topMargin=14 * mm,
        bottomMargin=16 * mm,
    )

    styles = getSampleStyleSheet()
    inst_style = ParagraphStyle(
        "InstTitle",
        parent=styles["Normal"],
        fontSize=9,
        textColor=colors.HexColor("#2563EB"),
        fontName="Helvetica-Bold",
        spaceAfter=2,
    )
    h1_style = ParagraphStyle(
        "ReportH1",
        parent=styles["Heading1"],
        fontSize=15,
        textColor=colors.HexColor("#0F172A"),
        spaceAfter=4,
    )
    sub_style = ParagraphStyle(
        "ReportSub",
        parent=styles["Normal"],
        fontSize=9.5,
        textColor=colors.HexColor("#475569"),
        spaceAfter=10,
    )
    cell_style = ParagraphStyle("CellText", parent=styles["Normal"], fontSize=8, leading=10)
    hdr_style = ParagraphStyle(
        "HdrText", parent=styles["Normal"], fontSize=8.5, fontName="Helvetica-Bold", textColor=colors.white
    )

    story: list[Any] = [
        Paragraph("A. P. SHAH INSTITUTE OF TECHNOLOGY, THANE • CSE (DATA SCIENCE)", inst_style),
        Paragraph(title, h1_style),
        Paragraph(f"{subtitle} • Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}", sub_style),
    ]

    if summary_items:
        kv_rows = []
        row_buf: list[Any] = []
        for idx, (k, v) in enumerate(summary_items):
            row_buf.append(Paragraph(f"<b>{k}:</b> {v}", cell_style))
            if len(row_buf) == 3 or idx == len(summary_items) - 1:
                while len(row_buf) < 3:
                    row_buf.append("")
                kv_rows.append(row_buf)
                row_buf = []
        kv_tbl = Table(kv_rows, colWidths=[doc.width / 3.0] * 3)
        kv_tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F1F5F9")),
                    ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                    ("INNERGRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#E2E8F0")),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                    ("LEFTPADDING", (0, 0), (-1, -1), 7),
                ]
            )
        )
        story.extend([kv_tbl, Spacer(1, 10)])

    if df.empty:
        story.append(Paragraph("No records available for the selected report scope.", styles["Normal"]))
    else:
        clean_df = df.copy().fillna("—")
        # Cap columns to fit cleanly on A4 width if extremely wide
        cols = list(clean_df.columns)[:12]
        clean_df = clean_df[cols]
        table_data = [[Paragraph(str(c), hdr_style) for c in cols]]
        for row in clean_df.itertuples(index=False, name=None):
            table_data.append([Paragraph(str(val), cell_style) for val in row])

        col_w = doc.width / max(len(cols), 1)
        data_tbl = Table(table_data, colWidths=[col_w] * len(cols), repeatRows=1)
        data_tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E3A8A")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                    ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E1")),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        story.append(data_tbl)

    story.extend(
        [
            Spacer(1, 16),
            Paragraph(
                "Prepared by: ________________________ &nbsp;&nbsp;&nbsp;&nbsp; Verified by (HOD CSE-DS): ________________________",
                sub_style,
            ),
        ]
    )
    doc.build(story)
    return buf.getvalue()
