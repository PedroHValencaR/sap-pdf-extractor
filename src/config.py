"""Centralized configuration for paths, OCR settings, target fields, and regex patterns."""

from __future__ import annotations

from pathlib import Path

# ---------------------------------------------------------------------------
# Directory & File Paths
# ---------------------------------------------------------------------------
BASE_DIR: Path = Path(__file__).resolve().parent.parent
INPUT_DIR: Path = BASE_DIR / "input_pdfs"
OUTPUT_DIR: Path = BASE_DIR / "output_excel"
LOG_DIR: Path = BASE_DIR / "logs"
LOG_FILE: Path = LOG_DIR / "extractor.log"
DEFAULT_OUTPUT_FILENAME: str = "sap_extracted_data.xlsx"

# ---------------------------------------------------------------------------
# OCR & PDF Reading Settings
# ---------------------------------------------------------------------------
# Tesseract language codes (install additional .traineddata files as needed).
OCR_LANGUAGE: str = "eng+por"

# If native extracted text has fewer non-whitespace characters than this
# threshold, fall back to rendering each page as an image and running OCR.
MIN_TEXT_THRESHOLD: int = 50

# Rendering resolution (DPI) for OCR page rasterization.
OCR_DPI: int = 300

# Optional explicit path to the Tesseract executable (leave None to auto-detect).
TESSERACT_CMD: str | None = None

# Common Windows installation paths checked during auto-detection.
WINDOWS_TESSERACT_CANDIDATES: tuple[Path, ...] = (
    Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe"),
    Path(r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"),
    Path.home() / "AppData" / "Local" / "Programs" / "Tesseract-OCR" / "tesseract.exe",
)

# ---------------------------------------------------------------------------
# Target Fields & Excel Export Schema
# ---------------------------------------------------------------------------
TARGET_FIELDS: tuple[str, ...] = (
    "document_number",
    "document_date",
    "vendor_cnpj",
    "cost_center",
    "total_amount",
    "status",
)

FIELD_LABELS: dict[str, str] = {
    "document_number": "Document_Number",
    "document_date": "Document_Date",
    "vendor_cnpj": "Vendor_CNPJ",
    "cost_center": "Cost_Center",
    "total_amount": "Total_Amount",
    "status": "Status",
}

SHEET_EXTRACTED_DATA: str = "Extracted_Data"
SHEET_PROCESSING_LOG: str = "Processing_Log"

# Excel styling constants
HEADER_FILL_COLOR: str = "1F4E79"
HEADER_FONT_COLOR: str = "FFFFFF"
ZEBRA_FILL_COLOR: str = "F2F6FA"
BORDER_COLOR: str = "D0D7DE"
FONT_FAMILY: str = "Calibri"
MIN_COL_WIDTH: int = 12
MAX_COL_WIDTH: int = 50

# ---------------------------------------------------------------------------
# Extensible Regex Patterns
# ---------------------------------------------------------------------------
# Each field maps to an ordered list of regex patterns. The first pattern that
# matches wins. Patterns are compiled with re.IGNORECASE | re.MULTILINE.
# Each pattern should capture the target value in group(1).
# Adapt or prepend patterns here to match your specific SAP SmartForms / Adobe
# Forms layouts.
FIELD_PATTERNS: dict[str, list[str]] = {
    "document_number": [
        r"(?:Purchase\s+Order|PO\s*(?:Number|No\.?|#)|Pedido\s+de\s+Compra|N[º°]\s*do\s*Pedido)\s*[:#\-]?\s*([A-Z0-9][A-Z0-9\-/]{3,20})",
        r"(?:Document\s*(?:Number|No\.?)|Doc\.?\s*(?:Number|No\.?)|N[º°]\s*(?:do\s*)?Documento)\s*[:#\-]?\s*([A-Z0-9][A-Z0-9\-/]{3,20})",
        r"\b(45\d{8})\b",  # Standard 10-digit SAP Purchase Order range (45xxxxxxxx)
    ],
    "document_date": [
        r"(?:Document\s+Date|PO\s+Date|Posting\s+Date|Order\s+Date|Data\s+do\s+Documento|Data\s+de\s+Emiss[aã]o|Data)\s*[:\-]?\s*(\d{2}[./\-]\d{2}[./\-]\d{4}|\d{4}[./\-]\d{2}[./\-]\d{2})",
        r"\b(\d{2}[./\-]\d{2}[./\-]\d{4})\b",
    ],
    "vendor_cnpj": [
        r"(?:CNPJ|Tax\s*(?:ID|No\.?)|NIF)\s*[:\-]?\s*(\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2})",
        r"\b(\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2})\b",
        r"(?:Vendor|Supplier|Fornecedor)\s*[:\-]?\s*([A-Za-z0-9][A-Za-z0-9 &.,\-/]{2,60})",
    ],
    "cost_center": [
        r"(?:Cost\s+Center|Cost\s+Centre|Centro\s+de\s+Custo|C\.?\s*Custo)\s*[:#\-]?\s*([A-Z0-9][A-Z0-9\-_]{2,20})",
    ],
    "total_amount": [
        r"(?:Grand\s+Total|Total\s+Amount|Net\s+Value|Valor\s+Total|Total\s+Geral|Total\s+L[ií]quido)\s*[:\-]?\s*(?:R\$|BRL|USD|EUR|US\$|\$)?\s*([\d.,]+)",
        r"(?:Total)\s*[:\-]?\s*(?:R\$|BRL|USD|EUR|US\$|\$)\s*([\d.,]+)",
    ],
    "status": [
        r"(?i)(?:Document[ \t]+Status|Release[ \t]+Status|Status|Situa[cç][aã]o)[ \t]*[:\-][ \t]*(Approved|Pending|Rejected|Cancelled|Completed|Open|Closed|Aprovado|Pendente|Rejeitado|Cancelado|Conclu[ií]do|Aberto|Fechado)\b",
        r"(?i)(?:Document[ \t]+Status|Release[ \t]+Status|Status|Situa[cç][aã]o)[ \t]*[:\-][ \t]*([A-Za-zÀ-ÿ][A-Za-zÀ-ÿ \t\-]{2,30}?)(?=[ \t]*(?:\r?\n|$))",
    ],
}
