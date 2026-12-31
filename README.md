# SAP PDF Extractor

A modular Python pipeline that extracts structured business data from **SAP PDF documents**—supporting both native digital PDFs and scanned image PDFs via automatic OCR fallback—and exports the results into a clean, **Power BI-ready Excel (`.xlsx`) workbook**.

## Project Structure

```text
sap-pdf-extractor/
├── input_pdfs/          # Place incoming SAP PDF documents here
├── output_excel/        # Generated Excel workbooks are saved here
├── logs/                # Execution logs (extractor.log)
├── src/
│   ├── __init__.py
│   ├── config.py        # Paths, OCR settings, target fields, regex patterns
│   ├── pdf_reader.py    # PyMuPDF native text extraction + pytesseract OCR fallback
│   ├── parser.py        # Regex field extraction, date/currency normalization, confidence score
│   └── exporter.py      # Formatted two-sheet Excel export (pandas + openpyxl)
├── main.py              # CLI entry point and batch orchestrator
├── requirements.txt     # Python dependencies
└── README.md
```

## Features

- **Hybrid PDF Extraction:** Uses **PyMuPDF (`fitz`)** for fast native text extraction and automatically falls back to **Tesseract OCR** when extracted text is below a configurable character threshold.
- **Centralized Regex Configuration:** All field patterns live in `src/config.py`, making it easy to tune patterns for custom SAP SmartForms or Adobe Forms layouts.
- **Data Normalization & Confidence Scoring:** Parses localized dates (`DD/MM/YYYY`, `DD.MM.YYYY`, `YYYY-MM-DD`) and amounts (`1.234,56` or `1,234.56`), and reports a confidence score and missing fields per document.
- **Power BI-Ready Excel Output:** Exports two styled, auto-filtered worksheets:
  - `Extracted_Data`: Clean schema with proper Excel date, currency/number, and percentage types.
  - `Processing_Log`: Audit trail showing filename, extraction method (`Native` / `OCR` / `Failed`), status (`Success` / `Partial` / `Failed`), page count, character count, missing fields, and error details.
- **Resilient Batch Processing:** Handles empty input folders, corrupt/locked PDFs, and missing Tesseract binaries gracefully without crashing the batch.

## Setup

### 1. Create a Virtual Environment & Install Dependencies

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2. Install Tesseract OCR on Windows (Required for Scanned PDFs)

If all your SAP PDFs contain native selectable text, Tesseract is not required. For scanned/image-based PDFs:

1. Download the Windows installer from the UB Mannheim Tesseract repository:
   https://github.com/UB-Mannheim/tesseract/wiki
2. Run the installer (default path: `C:\Program Files\Tesseract-OCR\`).
3. During installation, expand **Additional language data (download)** and select **Portuguese** (if processing Portuguese SAP documents alongside English).
4. Add `C:\Program Files\Tesseract-OCR` to your Windows **PATH** environment variable (or set `TESSERACT_CMD` explicitly in `src/config.py`).
5. Verify the installation in a new PowerShell window:

```powershell
tesseract --version
tesseract --list-langs
```

## Usage

1. Copy one or more SAP PDF documents into `input_pdfs/`.
2. Run the pipeline:

```powershell
python main.py
```

3. Retrieve the generated workbook from `output_excel/sap_extracted_data.xlsx` and review logs in `logs/extractor.log`.

### Optional CLI Flags

| Flag | Default | Description |
| :--- | :--- | :--- |
| `--input-dir` | `input_pdfs/` | Folder to scan for `.pdf` files |
| `--output` | `output_excel/sap_extracted_data.xlsx` | Output Excel workbook path |
| `--ocr-lang` | `eng+por` | Tesseract language code(s) |
| `--threshold` | `50` | Minimum non-whitespace chars before OCR fallback |
| `--dpi` | `300` | Rasterization DPI for OCR |
| `--verbose` | `False` | Enable debug-level console logging |

Example:

```powershell
python main.py --input-dir ./input_pdfs --output ./output_excel/po_batch.xlsx --ocr-lang eng --dpi 300 --verbose
```

## Customizing Regex Patterns

Open [src/config.py](src/config.py) and adjust `FIELD_PATTERNS`. Each field maps to an ordered list of regular expressions; the first matching pattern wins, and capture group `1` holds the extracted value.

Target fields extracted by default:

- `document_number` (PO / Document Number)
- `document_date` (parsed to `datetime.date`)
- `vendor_cnpj` (CNPJ or Vendor name)
- `cost_center` (Cost Center)
- `total_amount` (parsed to `float`)
- `status` (Document / Release Status)

## Power BI Integration

When importing `output_excel/sap_extracted_data.xlsx` into Power BI Desktop:

- Connect to the `Extracted_Data` sheet for reporting visuals (`Document_Date` is typed as a date, `Total_Amount` as a numeric value, and `Confidence` as a percentage).
- Connect to the `Processing_Log` sheet for data quality monitoring (native vs. OCR ratio, failure rate, and missing-field alerts).

## Future Roadmap

- [ ] Add line-item (table) extraction for multi-row SAP Purchase Orders and Invoices.
- [ ] Add unit tests (`pytest`) with synthetic native and scanned SAP PDF fixtures.
- [ ] Support per-document-type templates (e.g., PO, Goods Receipt, Invoice/NF-e) selected automatically by header keywords.
- [ ] Add optional CSV/Parquet export alongside Excel for large-scale Power BI / data lake ingestion.
- [ ] Add duplicate-document detection based on `Document_Number` and file hash.
- [ ] Optional automated scheduling / watched-folder ingestion mode.
