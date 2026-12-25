"""Formatted Excel (.xlsx) report exporter using OpenPyXL."""

from io import BytesIO
from typing import Any

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
import pandas as pd


def export_sheets_to_excel_bytes(
    sheets: dict[str, pd.DataFrame],
    *,
    report_title: str = "APSIT CSE (Data Science) — Performance Report",
) -> bytes:
    """Export one or more DataFrames to a styled multi-sheet Excel workbook."""
    wb = openpyxl.Workbook()
    # Remove default sheet after creating named sheets
    default_ws = wb.active

    header_fill = PatternFill(start_color="1E3A8A", end_color="1E3A8A", fill_type="solid")
    header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    title_font = Font(name="Calibri", size=13, bold=True, color="0F172A")

    for sheet_name, df in sheets.items():
        clean_name = sheet_name[:31]
        ws = wb.create_sheet(title=clean_name)
        ws["A1"] = report_title
        ws["A1"].font = title_font

        if df.empty:
            ws["A3"] = "No records available for the selected scope."
            continue

        clean_df = df.copy().fillna("—")
        headers = [str(c) for c in clean_df.columns]

        for col_idx, h in enumerate(headers, start=1):
            cell = ws.cell(row=3, column=col_idx, value=h)
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center", vertical="center")

        for row_idx, row in enumerate(clean_df.itertuples(index=False, name=None), start=4):
            for col_idx, val in enumerate(row, start=1):
                safe_val: Any = val if isinstance(val, (int, float, str, bool)) else str(val)
                ws.cell(row=row_idx, column=col_idx, value=safe_val)

        ws.freeze_panes = "A4"

        for col_idx, col_name in enumerate(headers, start=1):
            max_len = max(
                [len(col_name)] + [len(str(v)) for v in clean_df.iloc[:, col_idx - 1].tolist()]
            )
            ws.column_dimensions[get_column_letter(col_idx)].width = min(max(max_len + 4, 12), 42)

    if default_ws is not None and len(wb.sheetnames) > 1:
        wb.remove(default_ws)

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()
