"""Power BI-ready Excel exporter using pandas and openpyxl."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import pandas as pd
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from src import config

logger = logging.getLogger(__name__)

_EXTRACTED_COLUMNS: list[str] = [
    "Source_File",
    "Document_Number",
    "Document_Date",
    "Vendor_CNPJ",
    "Cost_Center",
    "Total_Amount",
    "Status",
    "Confidence",
    "Missing_Fields",
    "Extraction_Method",
]

_LOG_COLUMNS: list[str] = [
    "Filename",
    "Extraction_Method",
    "Pages",
    "Char_Count",
    "Status",
    "Missing_Fields",
    "Error_Details",
    "Processed_At",
]

_NUMBER_FORMATS: dict[str, str] = {
    "Document_Date": "yyyy-mm-dd",
    "Total_Amount": "#,##0.00",
    "Confidence": "0.0%",
    "Pages": "#,##0",
    "Char_Count": "#,##0",
}

_STATUS_FONT_COLORS: dict[str, str] = {
    "Success": "1A7F37",
    "Partial": "9A6700",
    "Failed": "CF222E",
}


def _build_extracted_dataframe(records: list[dict[str, Any]]) -> pd.DataFrame:
    """Transform parsed document dictionaries into a typed DataFrame."""
    rows: list[dict[str, Any]] = []
    for rec in records:
        rows.append(
            {
                "Source_File": rec.get("source_file"),
                "Document_Number": rec.get("document_number"),
                "Document_Date": rec.get("document_date"),
                "Vendor_CNPJ": rec.get("vendor_cnpj"),
                "Cost_Center": rec.get("cost_center"),
                "Total_Amount": rec.get("total_amount"),
                "Status": rec.get("status"),
                "Confidence": rec.get("confidence"),
                "Missing_Fields": rec.get("missing_fields_str", "None"),
                "Extraction_Method": rec.get("extraction_method"),
            }
        )

    df = pd.DataFrame(rows, columns=_EXTRACTED_COLUMNS)
    if not df.empty:
        df["Document_Date"] = pd.to_datetime(df["Document_Date"], errors="coerce")
        df["Total_Amount"] = pd.to_numeric(df["Total_Amount"], errors="coerce")
        df["Confidence"] = pd.to_numeric(df["Confidence"], errors="coerce")
    return df


def _build_log_dataframe(log_records: list[dict[str, Any]]) -> pd.DataFrame:
    """Transform processing log dictionaries into a structured DataFrame."""
    df = pd.DataFrame(log_records, columns=_LOG_COLUMNS)
    if not df.empty:
        df["Pages"] = pd.to_numeric(df["Pages"], errors="coerce").fillna(0).astype(int)
        df["Char_Count"] = pd.to_numeric(df["Char_Count"], errors="coerce").fillna(0).astype(int)
    return df


def _style_worksheet(ws: Worksheet, highlight_status_col: bool = False) -> None:
    """Apply consistent Power BI-friendly formatting to an openpyxl worksheet."""
    header_fill = PatternFill(
        start_color=config.HEADER_FILL_COLOR,
        end_color=config.HEADER_FILL_COLOR,
        fill_type="solid",
    )
    header_font = Font(
        name=config.FONT_FAMILY,
        size=11,
        bold=True,
        color=config.HEADER_FONT_COLOR,
    )
    body_font = Font(name=config.FONT_FAMILY, size=10)
    zebra_fill = PatternFill(
        start_color=config.ZEBRA_FILL_COLOR,
        end_color=config.ZEBRA_FILL_COLOR,
        fill_type="solid",
    )
    thin_side = Side(style="thin", color=config.BORDER_COLOR)
    cell_border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)

    header_names: list[str] = []
    for col_idx, cell in enumerate(ws[1], start=1):
        col_name = str(cell.value or "")
        header_names.append(col_name)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="left", vertical="center")
        cell.border = cell_border

    ws.row_dimensions[1].height = 24
    ws.freeze_panes = "A2"

    for row_idx in range(2, ws.max_row + 1):
        is_zebra = row_idx % 2 == 1
        for col_idx in range(1, ws.max_column + 1):
            cell = ws.cell(row=row_idx, column=col_idx)
            col_name = header_names[col_idx - 1]
            cell.font = body_font
            cell.border = cell_border
            cell.alignment = Alignment(vertical="center")

            if is_zebra:
                cell.fill = zebra_fill

            if col_name in _NUMBER_FORMATS and cell.value is not None:
                cell.number_format = _NUMBER_FORMATS[col_name]

            if highlight_status_col and col_name == "Status" and isinstance(cell.value, str):
                color = _STATUS_FONT_COLORS.get(cell.value)
                if color:
                    cell.font = Font(name=config.FONT_FAMILY, size=10, bold=True, color=color)

    # Auto-adjust column widths based on header and cell contents
    for col_idx, col_name in enumerate(header_names, start=1):
        max_length = len(col_name)
        for row_idx in range(2, ws.max_row + 1):
            value = ws.cell(row=row_idx, column=col_idx).value
            if value is not None:
                value_str = str(value).split(" ")[0] if col_name == "Document_Date" else str(value)
                max_length = max(max_length, len(value_str))
        adjusted_width = min(max(max_length + 4, config.MIN_COL_WIDTH), config.MAX_COL_WIDTH)
        ws.column_dimensions[get_column_letter(col_idx)].width = adjusted_width

    if ws.max_row >= 1 and ws.max_column >= 1:
        ws.auto_filter.ref = ws.dimensions


def export_to_excel(
    extracted_records: list[dict[str, Any]],
    log_records: list[dict[str, Any]],
    output_path: Path,
) -> Path:
    """Export extracted SAP data and processing logs to a formatted Excel workbook.

    Creates two sheets:
    - ``Extracted_Data``: Typed numeric/date columns, filters, styled headers.
    - ``Processing_Log``: File-level extraction method, status, and missing fields.

    Args:
        extracted_records: List of parsed document dictionaries.
        log_records: List of file processing log dictionaries.
        output_path: Destination ``.xlsx`` file path.

    Returns:
        The resolved ``Path`` to the written workbook.
    """
    output_path = output_path.resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)

    df_extracted = _build_extracted_dataframe(extracted_records)
    df_log = _build_log_dataframe(log_records)

    with pd.ExcelWriter(output_path, engine="openpyxl", datetime_format="yyyy-mm-dd") as writer:
        df_extracted.to_excel(writer, sheet_name=config.SHEET_EXTRACTED_DATA, index=False)
        df_log.to_excel(writer, sheet_name=config.SHEET_PROCESSING_LOG, index=False)

        ws_extracted = writer.sheets[config.SHEET_EXTRACTED_DATA]
        ws_log = writer.sheets[config.SHEET_PROCESSING_LOG]

        _style_worksheet(ws_extracted, highlight_status_col=False)
        _style_worksheet(ws_log, highlight_status_col=True)

    logger.info("Exported Excel workbook to '%s'.", output_path)
    return output_path
