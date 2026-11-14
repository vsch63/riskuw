"""Safe, deliberately small preprocessing layer for medical documents."""
from __future__ import annotations

import io
from dataclasses import dataclass, field

from routers.file_security import sanitise_extracted_text


@dataclass
class PreprocessedDocument:
    mime_type: str
    text: str
    page_count: int
    page_images: list[bytes] = field(default_factory=list)


def _pdf_text(file_bytes: bytes) -> tuple[str, int]:
    import pdfplumber

    parts: list[str] = []
    with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
        for page in pdf.pages:
            text = page.extract_text() or ""
            if text.strip():
                parts.append(text)
            for table in page.extract_tables() or []:
                for row in table or []:
                    row_text = " | ".join(str(cell or "") for cell in row)
                    if row_text.strip():
                        parts.append(row_text)
        return sanitise_extracted_text("\n".join(parts)), len(pdf.pages)


def _render_pdf_pages(file_bytes: bytes, max_pages: int = 8) -> list[bytes]:
    """Render only when a PDF has no selectable text; avoids a full OCR stack."""
    import fitz

    doc = fitz.open(stream=file_bytes, filetype="pdf")
    images: list[bytes] = []
    try:
        for page in doc[:max_pages]:
            pix = page.get_pixmap(matrix=fitz.Matrix(1.5, 1.5), alpha=False)
            images.append(pix.tobytes("png"))
    finally:
        doc.close()
    return images


def preprocess_document(file_bytes: bytes, mime_type: str) -> PreprocessedDocument:
    """Extract selectable text and prepare image content for Claude if needed."""
    if mime_type == "application/pdf":
        text, page_count = _pdf_text(file_bytes)
        return PreprocessedDocument(
            mime_type=mime_type,
            text=text,
            page_count=page_count,
            page_images=[] if text else _render_pdf_pages(file_bytes),
        )

    if mime_type.startswith("image/"):
        return PreprocessedDocument(mime_type=mime_type, text="", page_count=1,
                                    page_images=[file_bytes])

    raise ValueError(f"Unsupported medical document MIME type: {mime_type}")
