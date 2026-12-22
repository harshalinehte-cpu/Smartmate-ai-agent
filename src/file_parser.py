"""Document parsing utilities for TXT and PDF uploads."""

from __future__ import annotations

import io
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from src.config import MAX_UPLOAD_SIZE_MB


class FileParseError(Exception):
    """Raised when an uploaded or local file cannot be read or parsed."""


@dataclass
class ParsedDocument:
    """Extracted text and metadata from an uploaded TXT or PDF file."""

    filename: str
    file_type: str
    text: str
    word_count: int
    page_count: int


def extract_text_from_bytes(filename: str, raw_bytes: bytes) -> ParsedDocument:
    """Parse raw TXT or PDF bytes into a cleaned ParsedDocument."""
    if not filename:
        raise FileParseError("No filename was provided.")

    if not raw_bytes:
        raise FileParseError(f"The file '{filename}' is empty.")

    max_bytes = MAX_UPLOAD_SIZE_MB * 1024 * 1024
    if len(raw_bytes) > max_bytes:
        raise FileParseError(
            f"The file '{filename}' exceeds the {MAX_UPLOAD_SIZE_MB} MB size limit."
        )

    ext = Path(filename).suffix.lower()
    if ext == ".txt":
        text = _decode_txt_bytes(raw_bytes)
        cleaned = _clean_text(text)
        if not cleaned:
            raise FileParseError(f"The text file '{filename}' contains no readable text.")
        return ParsedDocument(
            filename=filename,
            file_type="TXT",
            text=cleaned,
            word_count=len(cleaned.split()),
            page_count=1,
        )

    if ext == ".pdf":
        text, page_count = _extract_pdf_bytes(raw_bytes, filename)
        cleaned = _clean_text(text)
        if not cleaned:
            raise FileParseError(
                f"No selectable text could be extracted from '{filename}'. "
                "It may be a scanned image-only PDF."
            )
        return ParsedDocument(
            filename=filename,
            file_type="PDF",
            text=cleaned,
            word_count=len(cleaned.split()),
            page_count=page_count,
        )

    raise FileParseError(
        f"Unsupported file type '{ext or 'unknown'}'. Please upload a .txt or .pdf file."
    )


def extract_text_from_upload(uploaded_file: BinaryIO | None) -> ParsedDocument:
    """Parse a Streamlit UploadedFile object safely."""
    if uploaded_file is None:
        raise FileParseError("Please upload a TXT or PDF file first.")

    filename = getattr(uploaded_file, "name", "")
    try:
        if hasattr(uploaded_file, "getvalue"):
            raw_bytes = uploaded_file.getvalue()
        else:
            raw_bytes = uploaded_file.read()
    except Exception as exc:
        raise FileParseError(f"Failed to read uploaded file '{filename}': {exc}") from exc

    return extract_text_from_bytes(filename, raw_bytes)


def extract_text_from_path(file_path: str | Path) -> ParsedDocument:
    """Parse a local TXT or PDF file path safely."""
    path = Path(file_path)
    if not path.exists() or not path.is_file():
        raise FileParseError(f"File not found: '{path}'.")

    try:
        raw_bytes = path.read_bytes()
    except OSError as exc:
        raise FileParseError(f"Could not read file '{path}': {exc}") from exc

    return extract_text_from_bytes(path.name, raw_bytes)


def _decode_txt_bytes(raw_bytes: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return raw_bytes.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise FileParseError("Could not decode the text file using standard encodings.")


def _extract_pdf_bytes(raw_bytes: bytes, filename: str) -> tuple[str, int]:
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise FileParseError(
            "PDF support requires the 'pypdf' package. Install it with: pip install pypdf"
        ) from exc

    try:
        reader = PdfReader(io.BytesIO(raw_bytes))
        if reader.is_encrypted:
            raise FileParseError(
                f"The PDF '{filename}' is password-protected and cannot be read."
            )
        pages_text: list[str] = []
        for page in reader.pages:
            extracted = page.extract_text() or ""
            if extracted.strip():
                pages_text.append(extracted)
        return "\n\n".join(pages_text), len(reader.pages)
    except FileParseError:
        raise
    except Exception as exc:
        raise FileParseError(
            f"The PDF '{filename}' could not be parsed (it may be corrupted): {exc}"
        ) from exc


def _clean_text(text: str) -> str:
    lines = [line.strip() for line in text.replace("\r\n", "\n").splitlines()]
    # Collapse excessive blank lines while keeping paragraph breaks.
    cleaned_lines: list[str] = []
    blank_run = 0
    for line in lines:
        if not line:
            blank_run += 1
            if blank_run <= 1:
                cleaned_lines.append("")
        else:
            blank_run = 0
            cleaned_lines.append(line)
    return "\n".join(cleaned_lines).strip()
