"""
Tests for retrieval result handling.

`format_results` is deliberately a free function rather than a method, so the
scoring and filtering rules can be tested without a database or an API key.
"""

from rag_engine import format_results


def _results(*triples):
    """Build a ChromaDB-shaped response from (document, metadata, distance)."""
    return {
        "documents": [[t[0] for t in triples]],
        "metadatas": [[t[1] for t in triples]],
        "distances": [[t[2] for t in triples]],
    }


def test_distance_is_converted_to_similarity():
    chunks = format_results(_results(("text", {"source": "a.md", "chunk_index": 0}, 0.25)))
    assert chunks[0]["score"] == 0.75
    assert chunks[0]["source"] == "a.md"
    assert chunks[0]["chunk_index"] == 0


def test_weak_matches_are_dropped():
    results = _results(
        ("strong", {"source": "a.md", "chunk_index": 0}, 0.1),   # score 0.9
        ("weak", {"source": "b.md", "chunk_index": 1}, 0.95),    # score 0.05
    )
    chunks = format_results(results, min_similarity=0.15)
    assert [c["text"] for c in chunks] == ["strong"]


def test_min_similarity_of_zero_keeps_everything():
    results = _results(
        ("a", {"source": "a.md", "chunk_index": 0}, 0.1),
        ("b", {"source": "b.md", "chunk_index": 1}, 0.99),
    )
    assert len(format_results(results, min_similarity=0.0)) == 2


def test_empty_response_returns_empty_list():
    assert format_results({"documents": [[]], "metadatas": [[]], "distances": [[]]}) == []
    assert format_results({}) == []


def test_missing_metadata_falls_back_to_placeholders():
    chunks = format_results(_results(("text", None, 0.0)), min_similarity=0.0)
    assert chunks[0]["source"] == "unknown"
    assert chunks[0]["chunk_index"] == -1
