"""Shared test setup: no real settings, no network, no real data files."""

import os
import tempfile
from pathlib import Path

# Environment variables win over a local .env file, so the tests never use
# real credentials, real PINs or a real database.
_TMP = Path(tempfile.mkdtemp(prefix="coach-tests-"))
os.environ.update(
    ENVIRONMENT="development",
    LLM_PROVIDER="ollama",
    EMBEDDING_PROVIDER="ollama",
    GEMINI_API_KEY="",
    YOUTUBE_API_KEY="",
    LANGFUSE_PUBLIC_KEY="",
    LANGFUSE_SECRET_KEY="",
    ATHLETE_PINS="{}",
    GOOGLE_SHEETS_CREDENTIALS_PATH=str(_TMP / "no-credentials.json"),
    DUCKDB_PATH=str(_TMP / "athletes.duckdb"),
    CHROMA_PERSIST_DIRECTORY=str(_TMP / "chroma"),
)

import pytest  # noqa: E402

from src.config import settings  # noqa: E402
from tests.fakes import FakeClient, FakeSpreadsheet  # noqa: E402

ANNA = "Anna Example"
BELA = "Bela Training"  # the word "training" used to win for every athlete


def as_athlete(name: str | None) -> dict:
    """The run configuration that the server builds from the login."""
    return {"configurable": {"athlete": name} if name else {}}


def small_block(squat: str, bench: str) -> list[list[str]]:
    return [
        ["", "Week 1"],
        ["Monday", "Exercise", "Sets", "Reps", "Weight", "RPE", "Actual"],
        ["", "Squat", "4", "5", squat, "7", ""],
        ["", "Bench press", "4", "5", bench, "7", ""],
    ]


@pytest.fixture
def two_athletes(monkeypatch, tmp_path):
    """Two fictional athletes with their own spreadsheet and one empty database."""
    sheets = {
        ANNA: FakeSpreadsheet(ANNA, {"C1B1": small_block("101", "51")}),
        BELA: FakeSpreadsheet(BELA, {"C1B1": small_block("202", "152")}),
    }
    client = FakeClient(list(sheets.values()))
    monkeypatch.setattr("src.tools.sheets._get_client", lambda *a, **k: client)
    monkeypatch.setattr(settings, "duckdb_path", tmp_path / "log.duckdb")
    return sheets
