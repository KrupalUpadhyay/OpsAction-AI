from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile

import pytest
from docx import Document

from app.data.documents import extract_document


def make_docx() -> bytes:
    document = Document()
    document.add_paragraph("October returns increased in the west region.")
    table = document.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "Region"
    table.cell(0, 1).text = "Returns"
    table.cell(1, 0).text = "West"
    table.cell(1, 1).text = "18"
    stream = BytesIO()
    document.save(stream)
    return stream.getvalue()


def test_docx_extraction_includes_paragraphs_and_table_text():
    extracted = extract_document(make_docx(), r"C:\uploads\returns.docx")

    assert extracted.filename == "returns.docx"
    assert extracted.file_type == "docx"
    assert "October returns increased" in extracted.text
    assert "West | 18" in extracted.text
    assert extracted.page_count is None


def test_document_rejects_unsupported_and_empty_files():
    with pytest.raises(ValueError, match="empty"):
        extract_document(b"", "report.pdf")
    with pytest.raises(ValueError, match="Only PDF and DOCX"):
        extract_document(b"text", "report.txt")


def test_docx_rejects_unsafe_zip_paths():
    stream = BytesIO()
    with ZipFile(stream, "w", ZIP_DEFLATED) as archive:
        archive.writestr("../outside.xml", "untrusted")

    with pytest.raises(ValueError, match="unsafe path"):
        extract_document(stream.getvalue(), "report.docx")


def test_pdf_parser_returns_clear_error_for_invalid_input():
    with pytest.raises(ValueError, match="parse uploaded PDF"):
        extract_document(b"not a PDF", "report.pdf")
