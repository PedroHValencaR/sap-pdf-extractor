"""PDF text extraction with automatic PyMuPDF native-to-OCR fallback."""

from __future__ import annotations

import logging
import shutil
from dataclasses import dataclass
from pathlib import Path

import fitz  # PyMuPDF
import pytesseract
from PIL import Image

from src import config

logger = logging.getLogger(__name__)


class TesseractNotFoundError(RuntimeError):
    """Raised when the Tesseract OCR executable cannot be located."""


@dataclass(slots=True)
class PDFReadResult:
    """Structured result of reading text from a single PDF file."""

    file_path: Path
    filename: str
    text: str
    extraction_method: str  # "Native", "OCR", or "Failed"
    page_count: int
    char_count: int
    error: str | None = None


def resolve_tesseract_cmd(explicit_path: str | None = None) -> str:
    """Locate and configure the Tesseract executable path.

    Checks, in order:
    1. ``explicit_path`` argument (or ``config.TESSERACT_CMD``)
    2. System ``PATH`` via ``shutil.which("tesseract")``
    3. Common Windows installation directories from ``config.WINDOWS_TESSERACT_CANDIDATES``

    Raises:
        TesseractNotFoundError: If Tesseract is not found in any location.
    """
    configured = explicit_path or config.TESSERACT_CMD
    if configured:
        candidate = Path(configured)
        if candidate.is_file():
            pytesseract.pytesseract.tesseract_cmd = str(candidate)
            return str(candidate)
        raise TesseractNotFoundError(
            f"Configured Tesseract executable not found at '{configured}'. "
            "Verify TESSERACT_CMD in src/config.py or install Tesseract OCR."
        )

    on_path = shutil.which("tesseract")
    if on_path:
        pytesseract.pytesseract.tesseract_cmd = on_path
        return on_path

    for candidate in config.WINDOWS_TESSERACT_CANDIDATES:
        if candidate.is_file():
            pytesseract.pytesseract.tesseract_cmd = str(candidate)
            return str(candidate)

    raise TesseractNotFoundError(
        "Tesseract OCR binary was not found on PATH or in standard Windows locations "
        "(e.g., C:\\Program Files\\Tesseract-OCR\\tesseract.exe). "
        "Please install Tesseract OCR and add it to PATH, or set TESSERACT_CMD in "
        "src/config.py. See README.md for installation instructions."
    )


def _extract_native_text(doc: fitz.Document) -> str:
    """Extract embedded text from all pages of an open PyMuPDF document."""
    page_texts: list[str] = []
    for page in doc:
        page_texts.append(page.get_text("text"))
    return "\n".join(page_texts)


def _extract_ocr_text(
    doc: fitz.Document,
    ocr_language: str,
    dpi: int,
) -> str:
    """Render each page to an image and run Tesseract OCR."""
    resolve_tesseract_cmd()

    zoom = dpi / 72.0
    matrix = fitz.Matrix(zoom, zoom)
    ocr_pages: list[str] = []

    for page_index, page in enumerate(doc, start=1):
        logger.debug("Running OCR on page %d/%d (lang=%s, dpi=%d)", page_index, len(doc), ocr_language, dpi)
        pix = page.get_pixmap(matrix=matrix, colorspace=fitz.csRGB, alpha=False)
        image = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        try:
            page_text = pytesseract.image_to_string(image, lang=ocr_language)
        except pytesseract.TesseractNotFoundError as exc:
            raise TesseractNotFoundError(
                "Tesseract OCR could not be executed. Ensure it is installed and "
                "accessible on PATH, or configure TESSERACT_CMD in src/config.py."
            ) from exc
        ocr_pages.append(page_text)

    return "\n".join(ocr_pages)


def _count_non_whitespace(text: str) -> int:
    """Return the count of non-whitespace characters in ``text``."""
    return len("".join(text.split()))


def read_pdf(
    pdf_path: Path,
    min_text_threshold: int = config.MIN_TEXT_THRESHOLD,
    ocr_language: str = config.OCR_LANGUAGE,
    ocr_dpi: int = config.OCR_DPI,
) -> PDFReadResult:
    """Read text from a PDF using native extraction with automatic OCR fallback.

    Args:
        pdf_path: Path to the target PDF file.
        min_text_threshold: Minimum non-whitespace character count required to
            accept native text extraction without falling back to OCR.
        ocr_language: Tesseract language code string (e.g., ``"eng+por"``).
        ocr_dpi: DPI used when rasterizing pages for OCR.

    Returns:
        A ``PDFReadResult`` containing the extracted text, method used
        (``"Native"``, ``"OCR"``, or ``"Failed"``), page count, and error info.
    """
    filename = pdf_path.name

    try:
        with fitz.open(pdf_path) as doc:
            if doc.needs_pass:
                error_msg = "PDF is password-protected or encrypted."
                logger.warning("Skipping '%s': %s", filename, error_msg)
                return PDFReadResult(
                    file_path=pdf_path,
                    filename=filename,
                    text="",
                    extraction_method="Failed",
                    page_count=len(doc),
                    char_count=0,
                    error=error_msg,
                )

            page_count = len(doc)
            if page_count == 0:
                error_msg = "PDF contains no pages."
                logger.warning("Skipping '%s': %s", filename, error_msg)
                return PDFReadResult(
                    file_path=pdf_path,
                    filename=filename,
                    text="",
                    extraction_method="Failed",
                    page_count=0,
                    char_count=0,
                    error=error_msg,
                )

            native_text = _extract_native_text(doc)
            native_chars = _count_non_whitespace(native_text)

            if native_chars >= min_text_threshold:
                logger.info(
                    "Extracted '%s' via Native text (%d page(s), %d chars).",
                    filename,
                    page_count,
                    native_chars,
                )
                return PDFReadResult(
                    file_path=pdf_path,
                    filename=filename,
                    text=native_text,
                    extraction_method="Native",
                    page_count=page_count,
                    char_count=native_chars,
                )

            logger.info(
                "Native text for '%s' below threshold (%d < %d chars); falling back to OCR.",
                filename,
                native_chars,
                min_text_threshold,
            )

            try:
                ocr_text = _extract_ocr_text(doc, ocr_language=ocr_language, dpi=ocr_dpi)
                ocr_chars = _count_non_whitespace(ocr_text)
                logger.info(
                    "Extracted '%s' via OCR (%d page(s), %d chars).",
                    filename,
                    page_count,
                    ocr_chars,
                )
                return PDFReadResult(
                    file_path=pdf_path,
                    filename=filename,
                    text=ocr_text,
                    extraction_method="OCR",
                    page_count=page_count,
                    char_count=ocr_chars,
                )
            except TesseractNotFoundError as exc:
                logger.error("OCR unavailable for '%s': %s", filename, exc)
                return PDFReadResult(
                    file_path=pdf_path,
                    filename=filename,
                    text=native_text,
                    extraction_method="Failed",
                    page_count=page_count,
                    char_count=native_chars,
                    error=str(exc),
                )
            except pytesseract.TesseractError as exc:
                error_msg = f"Tesseract OCR error (check language pack '{ocr_language}'): {exc}"
                logger.error("OCR failed for '%s': %s", filename, error_msg)
                return PDFReadResult(
                    file_path=pdf_path,
                    filename=filename,
                    text=native_text,
                    extraction_method="Failed",
                    page_count=page_count,
                    char_count=native_chars,
                    error=error_msg,
                )

    except (fitz.FileDataError, fitz.EmptyFileError) as exc:
        error_msg = f"Corrupt or unreadable PDF file: {exc}"
        logger.error("Failed to open '%s': %s", filename, error_msg)
        return PDFReadResult(
            file_path=pdf_path,
            filename=filename,
            text="",
            extraction_method="Failed",
            page_count=0,
            char_count=0,
            error=error_msg,
        )
    except Exception as exc:
        error_msg = f"Unexpected error while reading PDF: {exc}"
        logger.exception("Unexpected failure reading '%s'", filename)
        return PDFReadResult(
            file_path=pdf_path,
            filename=filename,
            text="",
            extraction_method="Failed",
            page_count=0,
            char_count=0,
            error=error_msg,
        )
