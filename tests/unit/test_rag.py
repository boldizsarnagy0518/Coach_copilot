"""The knowledge base, with simple word-count embeddings instead of a model."""

import pytest
from langchain_core.embeddings import Embeddings

from src import rag
from src.config import settings


class WordEmbeddings(Embeddings):
    """Texts with the same words are close to each other."""

    def embed_query(self, text):
        vector = [0.01] * 64
        for word in text.lower().split():
            vector[sum(map(ord, word.strip(".,?!"))) % 64] += 1.0
        return vector

    def embed_documents(self, texts):
        return [self.embed_query(t) for t in texts]


@pytest.fixture
def knowledge(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(settings, "chroma_persist_directory", tmp_path / "chroma")
    monkeypatch.setattr(settings, "knowledge_directory", tmp_path / "data")
    monkeypatch.setattr(rag, "get_embeddings", WordEmbeddings)
    monkeypatch.setattr(rag, "_indexed", False)
    notes = tmp_path / "data" / "notes"
    notes.mkdir(parents=True)
    (notes / "cues.md").write_text("Brace before the descent.", encoding="utf-8")
    return tmp_path


def count():
    return rag.get_base_vectorstore()._collection.count()


def test_files_are_indexed_once(knowledge):
    assert rag.index_base_knowledge() == 1
    assert rag.index_base_knowledge() == 0
    assert count() == 1


def test_files_are_indexed_later_when_the_model_was_missing_at_the_start(knowledge):
    found = rag.search("brace descent")
    assert [d.page_content for d, _ in found] == ["Brace before the descent."]


def test_changed_and_deleted_files_are_followed(knowledge):
    rag.index_base_knowledge()
    note = knowledge / "data" / "notes" / "cues.md"
    note.write_text("Film from the side.", encoding="utf-8")
    rag.index_base_knowledge()
    assert [d.page_content for d, _ in rag.search("film side")] == ["Film from the side."]
    note.unlink()
    rag.index_base_knowledge()
    assert count() == 0


def test_a_users_transcript_is_found_with_its_time(knowledge):
    folder = knowledge / "data" / "transcripts"
    folder.mkdir()
    (folder / "README.md").write_text("not a transcript", encoding="utf-8")
    (folder / "My video.srt").write_text(
        "1\n00:01:05,000 --> 00:01:09,000\nPull the slack out of the bar.\n", encoding="utf-8"
    )
    rag.index_base_knowledge()
    doc, score = rag.search("slack out of the bar")[0]
    assert doc.metadata["source"] == "My video" and doc.metadata["place"] == "1:05"
    assert doc.metadata["kind"] == "video" and score > 0.5
