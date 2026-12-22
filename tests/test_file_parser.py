"""Unit tests for TXT and PDF file parsing and error handling."""

from __future__ import annotations

import io
import pytest

from src.file_parser import (
    FileParseError,
    extract_text_from_bytes,
    extract_text_from_path,
    extract_text_from_upload,
)


def _create_minimal_pdf_bytes(text: str = "Hello SmartMate PDF") -> bytes:
    """Create a valid single-page PDF in memory with selectable text."""
    # Minimal valid PDF 1.4 with standard Helvetica font
    stream_content = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode("latin-1")
    objects = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >> endobj\n",
        b"4 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n",
        f"5 0 obj << /Length {len(stream_content)} >> stream\n".encode("latin-1")
        + stream_content
        + b"\nendstream endobj\n",
    ]

    buf = io.BytesIO()
    buf.write(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(buf.tell())
        buf.write(obj)
    xref_pos = buf.tell()
    buf.write(f"xref\n0 {len(offsets)}\n".encode("latin-1"))
    buf.write(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        buf.write(f"{off:010d} 00000 n \n".encode("latin-1"))
    buf.write(
        f"trailer << /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF".encode(
            "latin-1"
        )
    )
    return buf.getvalue()


def test_parse_txt_bytes_and_path(tmp_path) -> None:
    content = "Python lists are mutable.\n\nTuples are immutable."
    doc = extract_text_from_bytes("notes.txt", content.encode("utf-8"))
    assert doc.file_type == "TXT"
    assert doc.word_count == 7
    assert "Python lists" in doc.text

    txt_file = tmp_path / "lecture.txt"
    txt_file.write_text(content, encoding="utf-8")
    doc2 = extract_text_from_path(txt_file)
    assert doc2.filename == "lecture.txt"
    assert doc2.word_count == 7


def test_parse_pdf_bytes() -> None:
    pdf_bytes = _create_minimal_pdf_bytes("SmartMate AI Productivity Notes")
    doc = extract_text_from_bytes("study_guide.pdf", pdf_bytes)
    assert doc.file_type == "PDF"
    assert doc.page_count == 1
    assert "SmartMate AI Productivity Notes" in doc.text


def test_parse_error_handling(tmp_path) -> None:
    # Missing upload
    with pytest.raises(FileParseError, match="Please upload"):
        extract_text_from_upload(None)

    # Missing file on disk
    with pytest.raises(FileParseError, match="File not found"):
        extract_text_from_path(tmp_path / "does_not_exist.txt")

    # Empty file
    with pytest.raises(FileParseError, match="empty"):
        extract_text_from_bytes("empty.txt", b"")

    # Unsupported extension
    with pytest.raises(FileParseError, match="Unsupported file type"):
        extract_text_from_bytes("slides.pptx", b"fake content")

    # Corrupted PDF
    with pytest.raises(FileParseError, match="could not be parsed"):
        extract_text_from_bytes("broken.pdf", b"not a real pdf file")
