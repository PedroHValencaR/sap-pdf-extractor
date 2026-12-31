"""Regex-based structured field extraction and normalization for SAP PDF text."""

from __future__ import annotations

import logging
import re
from datetime import date, datetime
from typing import Any

from src import config

logger = logging.getLogger(__name__)

_DATE_FORMATS: tuple[str, ...] = (
    "%d/%m/%Y",
    "%d.%m.%Y",
    "%d-%m-%Y",
    "%Y-%m-%d",
    "%Y/%m/%d",
    "%Y.%m.%d",
)


def parse_date(raw_value: str) -> date | None:
    """Parse a date string into a ``datetime.date`` object, or ``None`` if invalid."""
    cleaned = raw_value.strip()
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(cleaned, fmt).date()
        except ValueError:
            continue
    logger.debug("Could not parse date value: '%s'", raw_value)
    return None


def parse_amount(raw_value: str) -> float | None:
    """Parse a localized currency amount string into a ``float``.

    Supports both US (``1,234.56``) and Brazilian/European (``1.234,56``) formats.
    """
    cleaned = re.sub(r"[^\d.,]", "", raw_value.strip())
    if not cleaned:
        return None

    has_dot = "." in cleaned
    has_comma = "," in cleaned

    if has_dot and has_comma:
        # The rightmost separator is treated as the decimal mark.
        if cleaned.rfind(",") > cleaned.rfind("."):
            normalized = cleaned.replace(".", "").replace(",", ".")
        else:
            normalized = cleaned.replace(",", "")
    elif has_comma:
        # A single comma followed by 1-2 digits indicates a decimal separator.
        if cleaned.count(",") == 1 and len(cleaned.split(",")[1]) <= 2:
            normalized = cleaned.replace(",", ".")
        else:
            normalized = cleaned.replace(",", "")
    elif has_dot:
        # Multiple dots are thousands separators (e.g., 1.250.000).
        if cleaned.count(".") > 1:
            normalized = cleaned.replace(".", "")
        else:
            normalized = cleaned
    else:
        normalized = cleaned

    try:
        return float(normalized)
    except ValueError:
        logger.debug("Could not parse amount value: '%s'", raw_value)
        return None


def _clean_text_value(raw_value: str) -> str:
    """Collapse internal whitespace and strip trailing punctuation noise."""
    cleaned = re.sub(r"\s+", " ", raw_value).strip()
    return cleaned.strip(":;,- ")


def _extract_field(text: str, patterns: list[str]) -> str | None:
    """Return the first regex capture match for a field across ordered patterns."""
    for pattern in patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE | re.MULTILINE)
        if match:
            value = match.group(1) if match.lastindex else match.group(0)
            cleaned = _clean_text_value(value)
            if cleaned:
                return cleaned
    return None


def parse_document_text(
    text: str,
    filename: str,
    extraction_method: str,
    field_patterns: dict[str, list[str]] | None = None,
) -> dict[str, Any]:
    """Extract configured SAP fields from document text.

    Args:
        text: Raw text extracted from the PDF (native or OCR).
        filename: Name of the source PDF file.
        extraction_method: Method used to read the text (``"Native"`` / ``"OCR"``).
        field_patterns: Optional override for ``config.FIELD_PATTERNS``.

    Returns:
        A dictionary containing normalized field values, ``confidence`` (0.0–1.0),
        ``missing_fields`` (list of internal field names), ``missing_fields_str``,
        ``source_file``, and ``extraction_method``.
    """
    patterns_map = field_patterns if field_patterns is not None else config.FIELD_PATTERNS
    extracted: dict[str, Any] = {
        "source_file": filename,
        "extraction_method": extraction_method,
    }
    missing_fields: list[str] = []

    for field_name in config.TARGET_FIELDS:
        patterns = patterns_map.get(field_name, [])
        raw_match = _extract_field(text, patterns) if text else None

        if raw_match is None:
            extracted[field_name] = None
            missing_fields.append(field_name)
            continue

        if field_name == "document_date":
            parsed_date = parse_date(raw_match)
            extracted[field_name] = parsed_date
            if parsed_date is None:
                missing_fields.append(field_name)
        elif field_name == "total_amount":
            parsed_amount = parse_amount(raw_match)
            extracted[field_name] = parsed_amount
            if parsed_amount is None:
                missing_fields.append(field_name)
        else:
            extracted[field_name] = raw_match

    total_fields = len(config.TARGET_FIELDS)
    found_fields = total_fields - len(missing_fields)
    confidence = round(found_fields / total_fields, 2) if total_fields > 0 else 0.0

    extracted["confidence"] = confidence
    extracted["missing_fields"] = missing_fields
    extracted["missing_fields_str"] = ", ".join(missing_fields) if missing_fields else "None"

    return extracted
