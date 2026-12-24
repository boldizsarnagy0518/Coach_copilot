"""Tests for the current RAG module utilities."""

from src.rag import format_scored_results, load_text


class DummyDoc:
    def __init__(self, content, source="test.md"):
        self.page_content = content
        self.metadata = {"source": source}


def test_load_text_returns_documents():
    docs = load_text("line1\nline2", source="note.md")
    assert len(docs) >= 1
    assert docs[0].metadata["source"] == "note.md"


def test_format_scored_results_includes_source_and_score():
    results = [(DummyDoc("squat cue"), 0.93), (DummyDoc("bench cue", "bench.md"), 0.85)]
    formatted = format_scored_results(results)

    assert "Source: test.md" in formatted
    assert "Relevance: 0.93" in formatted
    assert "squat cue" in formatted
    assert "Source: bench.md" in formatted
