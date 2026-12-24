"""Splitting uploaded text."""

from src.rag import load_text


def test_load_text_keeps_the_source():
    docs = load_text("line1\nline2", source="note.md")
    assert [d.metadata["source"] for d in docs] == ["note.md"]
