"""Tests for reading text out of supported file types."""

from ingest import SUPPORTED_EXTENSIONS, load_text


def test_docx_paragraphs_and_tables_are_extracted(tmp_path):
    from docx import Document

    doc = Document()
    doc.add_paragraph("Our refund window is 30 days.")
    table = doc.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "Plan"
    table.cell(0, 1).text = "Price"
    table.cell(1, 0).text = "Basic"
    table.cell(1, 1).text = "$10"
    path = tmp_path / "policy.docx"
    doc.save(str(path))

    text = load_text(path)

    assert "Our refund window is 30 days." in text
    assert "Basic | $10" in text


def test_markdown_is_read_as_plain_text(tmp_path):
    path = tmp_path / "faq.md"
    path.write_text("# FAQ\n\nWe ship worldwide.", encoding="utf-8")
    assert load_text(path) == "# FAQ\n\nWe ship worldwide."


def test_docx_is_a_supported_extension():
    assert ".docx" in SUPPORTED_EXTENSIONS
