from pathlib import Path
import fitz  # PyMuPDF

OUTPUT_DIR = Path("input_pdfs")
OUTPUT_DIR.mkdir(exist_ok=True)


def create_native_pdf() -> Path:
    doc = fitz.open()
    page = doc.new_page()

    text = """
    SAP PURCHASE ORDER (PO)
    ========================================
    Document Number: 4500012345
    Document Date: 15/12/2026
    Vendor / CNPJ: 12.345.678/0001-99
    Cost Center: CC-104200
    Status: Approved
    Total Amount: 14.580,50
    ========================================
    Item 10 - Industrial Sensor Module   Qty: 5   Price: 2.916,10
    """
    page.insert_text((50, 72), text, fontsize=11)
    path = OUTPUT_DIR / "sample_sap_native.pdf"
    doc.save(path)
    doc.close()
    return path


def create_scanned_pdf(source_pdf: Path) -> Path:
    """Renders the native PDF as a rasterized image PDF to force OCR fallback."""
    src_doc = fitz.open(source_pdf)
    pix = src_doc[0].get_pixmap(dpi=250)
    src_doc.close()

    img_doc = fitz.open()
    page = img_doc.new_page(width=pix.width, height=pix.height)
    page.insert_image(page.rect, pixmap=pix)
    path = OUTPUT_DIR / "sample_sap_scanned.pdf"
    img_doc.save(path)
    img_doc.close()
    return path


if __name__ == "__main__":
    native_path = create_native_pdf()
    scanned_path = create_scanned_pdf(native_path)
    print(f"Created: {native_path}")
    print(f"Created: {scanned_path}")