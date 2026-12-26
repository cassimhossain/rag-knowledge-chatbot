"""
Tests for the chunking pipeline.

Chunking is the part of a RAG system that silently ruins answer quality when
it goes wrong: chunks that are too large dilute the embedding, chunks that
lose text at the boundaries make facts unfindable. These tests pin down both.
"""

import pytest

from ingest import chunk_document, chunk_text, split_sections


def test_short_text_is_a_single_chunk():
    assert chunk_text("Hello world.", chunk_size=100, overlap=10) == ["Hello world."]


def test_empty_and_whitespace_input_produce_no_chunks():
    assert chunk_text("", chunk_size=100, overlap=10) == []
    assert chunk_text("   \n\n  \n\n ", chunk_size=100, overlap=10) == []


def test_no_chunk_exceeds_chunk_size():
    text = "\n\n".join(f"Paragraph {i}. " + "word " * 60 for i in range(20))
    chunks = chunk_text(text, chunk_size=500, overlap=100)
    assert chunks
    assert all(len(c) <= 500 for c in chunks), [len(c) for c in chunks]


def test_single_paragraph_longer_than_chunk_size_is_split():
    text = "x" * 2500
    chunks = chunk_text(text, chunk_size=500, overlap=100)
    assert len(chunks) > 1
    assert all(len(c) <= 500 for c in chunks)


def test_no_content_is_lost():
    """Every paragraph must survive somewhere in the output."""
    paragraphs = [f"Unique marker {i} in this paragraph." for i in range(30)]
    chunks = chunk_text("\n\n".join(paragraphs), chunk_size=200, overlap=40)
    joined = " ".join(chunks)
    for i in range(30):
        assert f"Unique marker {i} " in joined


def test_consecutive_chunks_overlap():
    """The tail of one chunk should reappear at the head of the next."""
    text = "\n\n".join(f"Sentence number {i} carries real content." for i in range(40))
    chunks = chunk_text(text, chunk_size=300, overlap=80)
    assert len(chunks) > 2
    overlapping = sum(
        1
        for prev, nxt in zip(chunks, chunks[1:], strict=False)
        if nxt[:40] and nxt[:40] in prev
    )
    assert overlapping > 0, "expected at least some chunks to share an overlap tail"


def test_chunks_are_never_empty_or_untrimmed():
    text = "\n\n\n\nFirst para.\n\n\n\nSecond para.\n\n"
    chunks = chunk_text(text, chunk_size=50, overlap=10)
    assert all(c == c.strip() for c in chunks)
    assert all(c for c in chunks)


def test_overlap_must_be_smaller_than_chunk_size():
    with pytest.raises(ValueError):
        chunk_text("some text", chunk_size=100, overlap=100)


def test_every_chunk_adds_new_content():
    """
    No chunk may be fully contained in its predecessor — that would be a pure
    duplicate, paid for at embedding time and useless at retrieval time.

    The paragraph uses unique tokens on purpose: with repeated characters,
    containment is true by coincidence rather than by redundancy.
    """
    para = " ".join(f"w{i}" for i in range(400))
    chunks = chunk_text(para, chunk_size=500, overlap=100)
    assert len(chunks) > 1
    for prev, nxt in zip(chunks, chunks[1:], strict=False):
        assert nxt not in prev


def test_markdown_sections_keep_their_heading_path():
    text = "# Guide\n\nIntro.\n\n## Returns\n\nWithin 30 days.\n\n### Bedding\n\nSealed only."
    assert split_sections(text) == [
        ("Guide", "Intro."),
        ("Guide > Returns", "Within 30 days."),
        ("Guide > Returns > Bedding", "Sealed only."),
    ]


def test_text_without_headings_is_one_section():
    assert split_sections("Plain text.\n\nMore text.") == [("", "Plain text.\n\nMore text.")]


def test_document_chunks_are_labelled_and_bounded():
    body = "\n\n".join("word " * 40 for _ in range(10))
    text = f"# Shop\n\n## Shipping\n\n{body}"
    chunks = chunk_document(text, chunk_size=300, overlap=50)
    assert len(chunks) > 1
    assert all(c.startswith("Shop > Shipping\n\n") for c in chunks)
    assert all(len(c) <= 300 for c in chunks), [len(c) for c in chunks]
