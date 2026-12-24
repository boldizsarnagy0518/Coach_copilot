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
    monkeypatch.setattr(rag, "get_embeddings", WordEmbeddings)
    notes = tmp_path / "data" / "notes"
    notes.mkdir(parents=True)
    (notes / "cues.md").write_text("Brace before the descent.", encoding="utf-8")
    return tmp_path


def count():
    return rag.get_base_vectorstore()._collection.count()


def test_forced_reindex_does_not_double_the_documents(knowledge):
    rag.index_base_knowledge()
    assert count() == 1
    rag.index_base_knowledge(force=True)
    assert count() == 1
