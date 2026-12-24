"""Tests for the current LLM provider selection layer."""

from unittest.mock import patch

from src import llm


def test_get_llm_returns_ollama_by_default():
    with patch.object(llm.settings, "llm_provider", "ollama"), patch.object(
        llm.settings, "gemini_api_key", None
    ), patch("src.llm.ChatOllama") as mock_ollama:
        sentinel = object()
        mock_ollama.return_value = sentinel

        result = llm.get_llm()

        assert result is sentinel
        mock_ollama.assert_called_once()


def test_get_llm_returns_gemini_when_configured():
    with patch.object(llm.settings, "llm_provider", "gemini"), patch.object(
        llm.settings, "gemini_api_key", "x"
    ), patch("src.llm.ChatGoogleGenerativeAI") as mock_gemini:
        sentinel = object()
        mock_gemini.return_value = sentinel

        result = llm.get_llm()

        assert result is sentinel
        mock_gemini.assert_called_once()


def test_get_fast_llm_sets_temperature_zero():
    with patch.object(llm.settings, "llm_provider", "ollama"), patch.object(
        llm.settings, "gemini_api_key", None
    ), patch("src.llm.ChatOllama") as mock_ollama:
        llm.get_fast_llm()
        kwargs = mock_ollama.call_args.kwargs
        assert kwargs["temperature"] == 0
