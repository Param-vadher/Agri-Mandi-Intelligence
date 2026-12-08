"""Downloadable CSV, Excel (.xlsx), and branded PDF report generator."""

from __future__ import annotations

from datetime import datetime, timezone
import io
from typing import Any, Dict, List, Optional

import openpyxl
from openpyxl.styles import Font, PatternFill
import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.core.security import sanitize_spreadsheet_cell


class ReportGenerator:
    """Generate formula-safe CSV, Excel, and branded PDF analytical reports."""

    @staticmethod
    def _sanitize_df(df: pd.DataFrame) -> pd.DataFrame:
        safe = df.copy()
        for col in safe.columns:
            if safe[col].dtype == object:
                safe[col] = safe[col].apply(sanitize_spreadsheet_cell)
        return safe

    @classmethod
    def to_csv_bytes(cls, df: pd.DataFrame) -> bytes:
        safe = cls._sanitize_df(df)
        return safe.to_csv(index=False).encode("utf-8-sig")

    @classmethod
    def to_excel_bytes(cls, df: pd.DataFrame, title: str = "AgriMandi Report") -> bytes:
        safe = cls._sanitize_df(df)
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "AgriMandi Data"

        ws.append([f"AgriMandi Intelligence — {title}"])
        ws["A1"].font = Font(bold=True, size=13, color="15803D")
        ws.append([f"Generated UTC: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')} | Analytical estimates only."])
        ws.append([])

        headers = list(safe.columns)
        ws.append(headers)
        header_row = ws.max_row
        fill = PatternFill(start_color="15803D", end_color="15803D", fill_type="solid")
        for col_idx in range(1, len(headers) + 1):
            cell = ws.cell(row=header_row, column=col_idx)
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = fill

        for _, row in safe.head(5000).iterrows():
            ws.append([None if pd.isna(v) else v for v in row.tolist()])

        for col in ws.columns:
            max_len = max((len(str(c.value or "")) for c in col[:100]), default=10)
            ws.column_dimensions[col[0].column_letter].width = min(38, max(12, max_len + 3))

        buf = io.BytesIO()
        wb.save(buf)
        return buf.getvalue()

    @classmethod
    def to_pdf_bytes(
        cls,
        df: pd.DataFrame,
        title: str,
        subtitle: str = "Agricultural Mandi Price Volatility & Arbitrage Analyzer",
        filters_summary: str = "All selected records",
        source_note: str = "AgriMandi Synthetic Demonstration Dataset (seed=42)",
    ) -> bytes:
        buf = io.BytesIO()
        use_landscape = len(df.columns) > 6
        pagesize = landscape(A4) if use_landscape else A4
        doc = SimpleDocTemplate(
            buf,
            pagesize=pagesize,
            leftMargin=14 * mm,
            rightMargin=14 * mm,
            topMargin=18 * mm,
            bottomMargin=16 * mm,
        )

        styles = getSampleStyleSheet()
        story: List[Any] = []
        story.append(Paragraph(f"<b>AgriMandi Intelligence — {title}</b>", styles["Title"]))
        story.append(Paragraph(f"{subtitle} | Smarter Markets. Better Decisions.", styles["Normal"]))
        story.append(Spacer(1, 6))
        story.append(
            Paragraph(
                f"<b>Filters:</b> {filters_summary}<br/>"
                f"<b>Data Source:</b> {source_note}<br/>"
                f"<b>Generated (UTC):</b> {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')}",
                styles["BodyText"],
            )
        )
        story.append(Spacer(1, 10))

        preview_df = df.head(60).copy()
        if preview_df.empty:
            story.append(Paragraph("No records matched the selected report filters.", styles["Normal"]))
        else:
            cols = list(preview_df.columns[:10])
            table_data = [cols]
            for _, row in preview_df[cols].iterrows():
                table_data.append(["" if pd.isna(v) else str(v)[:28] for v in row.tolist()])

            tbl = Table(table_data, repeatRows=1)
            tbl.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#15803D")),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                        ("FONTSIZE", (0, 0), (-1, -1), 7.5),
                        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F4F7F6")]),
                        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E1")),
                        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                        ("PADDING", (0, 0), (-1, -1), 4),
                    ]
                )
            )
            story.append(tbl)

        story.append(Spacer(1, 10))
        story.append(
            Paragraph(
                "<i>Disclaimer: Reported modal prices reflect published historical/demonstration figures rather than live trading quotes. "
                "Arbitrage margins and forecasts are analytical estimates and do not represent guaranteed financial outcomes.</i>",
                styles["Italic"],
            )
        )

        def _add_page_number(canvas, doc_obj):
            canvas.saveState()
            canvas.setFont("Helvetica", 8)
            canvas.setFillColor(colors.HexColor("#64748B"))
            canvas.drawRightString(pagesize[0] - 14 * mm, 9 * mm, f"AgriMandi Intelligence | Page {doc_obj.page}")
            canvas.restoreState()

        doc.build(story, onFirstPage=_add_page_number, onLaterPages=_add_page_number)
        return buf.getvalue()
