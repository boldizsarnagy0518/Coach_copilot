"""Which model is used, and what the user reads when it is missing."""

from types import SimpleNamespace

import pytest

from src import llm


@pytest.fixture(autouse=True)
def settings(monkeypatch):
    llm._gemini.cache_clear()
    llm._ollama.cache_clear()
    monkeypatch.setattr(llm, "ChatOllama", lambda **k: ("ollama", k["model"]))
    monkeypatch.setattr(llm, "ChatGoogleGenerativeAI", lambda **k: ("gemini", k["model"]))
    yield llm.settings
    llm._gemini.cache_clear()
    llm._ollama.cache_clear()


def test_ollama_is_the_default(settings):
    assert llm.get_llm() == ("ollama", settings.ollama_model)


def test_gemini_when_configured(settings, monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "gemini")
    assert "GEMINI_API_KEY" in llm.model_problem()
    monkeypatch.setattr(settings, "gemini_api_key", "x")
    assert llm.get_llm() == ("gemini", settings.gemini_model)
    assert llm.model_problem() == ""


def test_missing_server_and_missing_models_are_explained(settings, monkeypatch):
    def offline(*_, **__):
        raise ConnectionError

    monkeypatch.setattr(llm.httpx, "get", offline)
    assert "Start Ollama" in llm.model_problem()

    def installed(*names):
        reply = SimpleNamespace(json=lambda: {"models": [{"name": n} for n in names]})
        monkeypatch.setattr(llm.httpx, "get", lambda *_, **__: reply)

    installed("qwen2.5:3b")
    assert "ollama pull nomic-embed-text" in llm.model_problem()
    installed("qwen2.5:3b", "nomic-embed-text:latest")
    assert llm.model_problem() == ""
