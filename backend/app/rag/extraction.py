"""Text extraction for PDF, DOCX, and TXT maintenance documents.

Each extractor returns ordered sections that keep their source metadata
(page number for PDF, heading for DOCX) so citations survive chunking.
Scanned PDFs without a text layer are rejected explicitly - no fake OCR.
"""

from __future__ import annotations

import io
from dataclasses import dataclass

from app.rag.exceptions import DocumentExtractionError, UnsupportedDocumentError

SUPPORTED_EXTENSIONS = {"pdf", "docx", "txt"}


@dataclass(frozen=True)
class ExtractedSection:
    text: str
    page_number: int | None = None
    section: str | None = None


@dataclass(frozen=True)
class ExtractedDocument:
    file_type: str
    sections: tuple[ExtractedSection, ...]
    page_count: int | None = None


def detect_file_type(filename: str) -> str:
    extension = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if extension not in SUPPORTED_EXTENSIONS:
        raise UnsupportedDocumentError(
            f"Unsupported file type: {extension or 'none'}. Allowed: PDF, DOCX, TXT."
        )
    return extension


def extract_text(content: bytes, file_type: str) -> ExtractedDocument:
    if not content:
        raise DocumentExtractionError("The uploaded document is empty.")
    if file_type == "pdf":
        return _extract_pdf(content)
    if file_type == "docx":
        return _extract_docx(content)
    if file_type == "txt":
        return _extract_txt(content)
    raise UnsupportedDocumentError(f"Unsupported file type: {file_type}")


def _extract_pdf(content: bytes) -> ExtractedDocument:
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    try:
        reader = PdfReader(io.BytesIO(content))
        if reader.is_encrypted:
            raise DocumentExtractionError("Encrypted PDFs are not supported.")
        sections = []
        for index, page in enumerate(reader.pages, start=1):
            text = (page.extract_text() or "").strip()
            if text:
                sections.append(ExtractedSection(text=text, page_number=index))
    except PdfReadError as error:
        raise DocumentExtractionError(f"The PDF could not be parsed: {error}") from error
    if not sections:
        raise UnsupportedDocumentError(
            "The PDF contains no extractable text (it may be a scanned image). OCR is not available."
        )
    return ExtractedDocument(file_type="pdf", sections=tuple(sections), page_count=len(reader.pages))


def _extract_docx(content: bytes) -> ExtractedDocument:
    import docx

    try:
        document = docx.Document(io.BytesIO(content))
    except Exception as error:  # python-docx raises several unrelated types for bad input
        raise DocumentExtractionError(f"The DOCX could not be parsed: {error}") from error

    sections: list[ExtractedSection] = []
    current_heading: str | None = None
    buffer: list[str] = []

    def flush() -> None:
        text = "\n".join(buffer).strip()
        if text:
            sections.append(ExtractedSection(text=text, section=current_heading))
        buffer.clear()

    for paragraph in document.paragraphs:
        style = (paragraph.style.name or "").lower() if paragraph.style is not None else ""
        if paragraph.text.strip() and style.startswith("heading"):
            flush()
            current_heading = paragraph.text.strip()
            continue
        if paragraph.text.strip():
            buffer.append(paragraph.text)
    for table in document.tables:
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if cells:
                buffer.append(" | ".join(cells))
    flush()
    if not sections:
        raise DocumentExtractionError("The DOCX contains no extractable text.")
    return ExtractedDocument(file_type="docx", sections=tuple(sections))


def _extract_txt(content: bytes) -> ExtractedDocument:
    try:
        text = content.decode("utf-8")
    except UnicodeDecodeError as error:
        raise DocumentExtractionError(
            "The TXT file is not valid UTF-8; re-save it with UTF-8 encoding."
        ) from error
    cleaned = text.strip()
    if not cleaned:
        raise DocumentExtractionError("The TXT file contains no text.")
    return ExtractedDocument(file_type="txt", sections=(ExtractedSection(text=cleaned),))
