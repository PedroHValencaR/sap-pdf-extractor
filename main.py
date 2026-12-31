"""CLI entry point for the SAP PDF Extractor pipeline."""

from __future__ import annotations

import argparse
import logging
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from src import config
from src.exporter import export_to_excel
from src.parser import parse_document_text
from src.pdf_reader import read_pdf

logger = logging.getLogger("sap_pdf_extractor")


def setup_logging(log_file: Path, verbose: bool = False) -> None:
    """Configure root logging to both console and file."""
    log_file.parent.mkdir(parents=True, exist_ok=True)

    level = logging.DEBUG if verbose else logging.INFO
    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    root_logger = logging.getLogger()
    root_logger.setLevel(level)
    root_logger.handlers.clear()

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(level)
    console_handler.setFormatter(formatter)

    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(formatter)

    root_logger.addHandler(console_handler)
    root_logger.addHandler(file_handler)


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description=(
            "Extract structured data from SAP PDF documents (native text and scanned OCR) "
            "and export to a Power BI-ready Excel workbook."
        )
    )
    parser.add_argument(
        "--input-dir",
        type=Path,
        default=config.INPUT_DIR,
        help=f"Directory containing SAP PDF files (default: {config.INPUT_DIR})",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=config.OUTPUT_DIR / config.DEFAULT_OUTPUT_FILENAME,
        help=f"Destination Excel workbook path (default: {config.OUTPUT_DIR / config.DEFAULT_OUTPUT_FILENAME})",
    )
    parser.add_argument(
        "--ocr-lang",
        type=str,
        default=config.OCR_LANGUAGE,
        help=f"Tesseract OCR language code(s) (default: {config.OCR_LANGUAGE})",
    )
    parser.add_argument(
        "--threshold",
        type=int,
        default=config.MIN_TEXT_THRESHOLD,
        help=(
            "Minimum non-whitespace characters required from native text before "
            f"falling back to OCR (default: {config.MIN_TEXT_THRESHOLD})"
        ),
    )
    parser.add_argument(
        "--dpi",
        type=int,
        default=config.OCR_DPI,
        help=f"DPI used when rendering PDF pages for OCR (default: {config.OCR_DPI})",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Enable debug logging to console.",
    )
    return parser.parse_args()


def discover_pdfs(input_dir: Path) -> list[Path]:
    """Return sorted PDF file paths found directly inside ``input_dir``."""
    if not input_dir.exists():
        logger.warning("Input directory '%s' does not exist; creating it.", input_dir)
        input_dir.mkdir(parents=True, exist_ok=True)
        return []

    return sorted(
        path for path in input_dir.iterdir() if path.is_file() and path.suffix.lower() == ".pdf"
    )


def print_summary(
    total: int,
    native_count: int,
    ocr_count: int,
    failed_count: int,
    avg_confidence: float,
    output_path: Path | None,
) -> None:
    """Print a concise execution summary report to the console."""
    separator = "=" * 56
    print(f"\n{separator}")
    print("SAP PDF Extractor - Run Summary")
    print(separator)
    print(f"Total PDFs found      : {total}")
    print(f"Processed (Native)    : {native_count}")
    print(f"Processed (OCR)       : {ocr_count}")
    print(f"Failed / Skipped      : {failed_count}")
    print(f"Average Confidence    : {avg_confidence:.1%}")
    print(f"Excel Output          : {output_path if output_path else 'Not generated (no PDFs found)'}")
    print(f"Log File              : {config.LOG_FILE}")
    print(f"{separator}\n")


def run_pipeline(
    input_dir: Path,
    output_path: Path,
    ocr_lang: str,
    threshold: int,
    dpi: int,
) -> int:
    """Execute the full extract-parse-export pipeline."""
    logger.info("Starting SAP PDF extraction pipeline.")
    logger.info("Input directory: %s | Output file: %s", input_dir, output_path)

    pdf_files = discover_pdfs(input_dir)
    if not pdf_files:
        logger.warning(
            "No PDF files found in '%s'. Place SAP PDF documents in this folder and re-run.",
            input_dir,
        )
        print_summary(
            total=0,
            native_count=0,
            ocr_count=0,
            failed_count=0,
            avg_confidence=0.0,
            output_path=None,
        )
        return 0

    extracted_records: list[dict[str, Any]] = []
    log_records: list[dict[str, Any]] = []

    native_count = 0
    ocr_count = 0
    failed_count = 0
    confidence_scores: list[float] = []

    for pdf_path in pdf_files:
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        try:
            read_result = read_pdf(
                pdf_path=pdf_path,
                min_text_threshold=threshold,
                ocr_language=ocr_lang,
                ocr_dpi=dpi,
            )

            if read_result.extraction_method == "Failed":
                failed_count += 1
                log_records.append(
                    {
                        "Filename": read_result.filename,
                        "Extraction_Method": "Failed",
                        "Pages": read_result.page_count,
                        "Char_Count": read_result.char_count,
                        "Status": "Failed",
                        "Missing_Fields": ", ".join(config.TARGET_FIELDS),
                        "Error_Details": read_result.error or "Unknown read error",
                        "Processed_At": timestamp,
                    }
                )
                continue

            if read_result.extraction_method == "Native":
                native_count += 1
            elif read_result.extraction_method == "OCR":
                ocr_count += 1

            parsed = parse_document_text(
                text=read_result.text,
                filename=read_result.filename,
                extraction_method=read_result.extraction_method,
            )
            extracted_records.append(parsed)
            confidence_scores.append(parsed["confidence"])

            row_status = "Success" if not parsed["missing_fields"] else "Partial"
            log_records.append(
                {
                    "Filename": read_result.filename,
                    "Extraction_Method": read_result.extraction_method,
                    "Pages": read_result.page_count,
                    "Char_Count": read_result.char_count,
                    "Status": row_status,
                    "Missing_Fields": parsed["missing_fields_str"],
                    "Error_Details": "",
                    "Processed_At": timestamp,
                }
            )
        except Exception as exc:
            failed_count += 1
            logger.exception("Unexpected error processing '%s'", pdf_path.name)
            log_records.append(
                {
                    "Filename": pdf_path.name,
                    "Extraction_Method": "Failed",
                    "Pages": 0,
                    "Char_Count": 0,
                    "Status": "Failed",
                    "Missing_Fields": ", ".join(config.TARGET_FIELDS),
                    "Error_Details": str(exc),
                    "Processed_At": timestamp,
                }
            )

    exported_path = export_to_excel(
        extracted_records=extracted_records,
        log_records=log_records,
        output_path=output_path,
    )

    avg_confidence = (
        sum(confidence_scores) / len(confidence_scores) if confidence_scores else 0.0
    )

    print_summary(
        total=len(pdf_files),
        native_count=native_count,
        ocr_count=ocr_count,
        failed_count=failed_count,
        avg_confidence=avg_confidence,
        output_path=exported_path,
    )
    return 0


def main() -> None:
    """Application entry point."""
    args = parse_args()
    setup_logging(log_file=config.LOG_FILE, verbose=args.verbose)
    exit_code = run_pipeline(
        input_dir=args.input_dir,
        output_path=args.output,
        ocr_lang=args.ocr_lang,
        threshold=args.threshold,
        dpi=args.dpi,
    )
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
