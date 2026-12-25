"""Search in the user's own rulebooks, notes, video transcripts and uploads."""

import hashlib
import os
import re
import uuid
from pathlib import Path

from langchain_chroma import Chroma
from langchain_community.document_loaders import PyPDFLoader
from langchain_core.documents import Document
from langchain_google_genai import GoogleGenerativeAIEmbeddings
from langchain_ollama import OllamaEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter

from src.config import settings
from src.transcripts import load_transcript
from src.utils.logger import app_logger

# ChromaDB sends usage data to its makers by default. Nothing is sent from this app.
os.environ["ANONYMIZED_TELEMETRY"] = "False"

_indexed = False

_splitter = RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=100)


def embedding_model() -> str:
    if settings.embedding_provider == "gemini" and settings.gemini_api_key:
        return settings.gemini_embedding_model
    return settings.ollama_embedding_model


def get_embeddings():
    if embedding_model() == settings.gemini_embedding_model:
        return GoogleGenerativeAIEmbeddings(
            model=embedding_model(), google_api_key=settings.gemini_api_key
        )
    return OllamaEmbeddings(model=embedding_model(), base_url=settings.ollama_base_url)


def get_base_vectorstore() -> Chroma:
    """The knowledge base. Every embedding model has its own collection."""
    model = re.sub(r"[^a-zA-Z0-9]+", "-", embedding_model()).strip("-")
    return Chroma(
        collection_name=f"knowledge-{model}",
        embedding_function=get_embeddings(),
        persist_directory=str(settings.chroma_persist_directory),
        collection_metadata={"hnsw:space": "cosine"},
    )


def create_chat_vectorstore(chat_id: str | None = None) -> Chroma:
    """Documents uploaded in one chat. They are kept in memory only."""
    return Chroma(
        collection_name=f"chat-{chat_id or uuid.uuid4().hex[:8]}",
        embedding_function=get_embeddings(),
        collection_metadata={"hnsw:space": "cosine"},
    )


def load_pdf(path: str | Path, source: str = "") -> list[Document]:
    pages = PyPDFLoader(str(path)).load()
    for page in pages:
        page.metadata = {
            "source": source or Path(path).name,
            "place": f"page {page.metadata.get('page', 0) + 1}",
        }
    return _splitter.split_documents(pages)


def load_text(text: str, source: str = "upload") -> list[Document]:
    return _splitter.split_documents([Document(text, metadata={"source": source})])


def load_file(path: Path) -> list[Document]:
    kind = path.parent.name
    if kind == "transcripts":
        docs = load_transcript(path)
    elif path.suffix.lower() == ".pdf":
        docs = load_pdf(path)
    else:
        docs = load_text(path.read_text(encoding="utf-8"), source=path.stem)
    for doc in docs:
        doc.metadata["kind"] = {"rules": "rulebook", "notes": "note"}.get(kind, "video")
    return docs


def knowledge_files() -> dict[str, Path]:
    """The user's files with their content hash. README files only explain a folder."""
    patterns = {"rules": [".pdf"], "notes": [".md"], "transcripts": [".srt", ".vtt", ".txt"]}
    files = {}
    for folder, suffixes in patterns.items():
        for path in sorted((Path(settings.knowledge_directory) / folder).glob("*")):
            if path.suffix.lower() in suffixes and path.stem.lower() != "readme":
                files[hashlib.sha256(path.name.encode() + path.read_bytes()).hexdigest()] = path
    return files


def index_base_knowledge() -> int:
    """Index new and changed files, and forget deleted ones. Returns the new passages."""
    global _indexed
    store = get_base_vectorstore()
    files = knowledge_files()
    stored = {m["file"] for m in store.get(include=["metadatas"])["metadatas"]}
    for gone in stored - files.keys():
        store.delete(where={"file": gone})
    added = 0
    for file_hash, path in files.items():
        if file_hash in stored:
            continue
        docs = load_file(path)
        for doc in docs:
            doc.metadata["file"] = file_hash
        if docs:
            store.add_documents(docs)
            added += len(docs)
            app_logger.info(f"Indexed {path.name}: {len(docs)} passages")
        else:
            app_logger.warning(f"No text found in {path.name}")
    _indexed = True
    return added


def search(query: str, store: Chroma | None = None, k: int = 3) -> list[tuple[Document, float]]:
    """Best passages with their similarity (1 = same meaning)."""
    if store is None:
        if not _indexed:  # Ollama was not running when the app started
            index_base_knowledge()
        store = get_base_vectorstore()
    return [(doc, 1 - distance) for doc, distance in store.similarity_search_with_score(query, k=k)]
