"""The chat model. LLM_PROVIDER decides between Ollama and Gemini."""

import os
from functools import cache

import httpx
from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_ollama import ChatOllama

from src.config import settings
from src.utils.logger import agent_logger

load_dotenv()
_langfuse_handler = None


def _callbacks() -> list | None:
    """LangFuse tracing, only when both keys are set. It sends the chats to LangFuse."""
    global _langfuse_handler
    if not (os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv("LANGFUSE_SECRET_KEY")):
        return None
    if _langfuse_handler is None:
        try:
            from langfuse.langchain import CallbackHandler

            _langfuse_handler = CallbackHandler()
        except Exception as e:
            agent_logger.warning(f"LangFuse is not available: {e}")
            _langfuse_handler = False
    return [_langfuse_handler] if _langfuse_handler else None


def model_problem() -> str:
    """What the user has to do before the model can answer. Empty when it is ready."""
    if settings.llm_provider == "gemini":
        return "" if settings.gemini_api_key else "GEMINI_API_KEY is missing in the .env file."
    try:
        reply = httpx.get(f"{settings.ollama_base_url}/api/tags", timeout=3)
        installed = {m["name"] for m in reply.json()["models"]}
    except Exception:
        return (
            f"No language model: Ollama does not answer at {settings.ollama_base_url}. "
            "Start Ollama and reload this page. Until then, questions get no answer."
        )
    needed = [settings.ollama_model]
    if settings.embedding_provider == "ollama":
        needed.append(settings.ollama_embedding_model)
    missing = [m for m in needed if not {m, f"{m}:latest"} & installed]
    if not missing:
        return ""
    commands = "\n".join(f"ollama pull {m}" for m in missing)
    return f"A model is missing. Run this and reload the page:\n{commands}"


MAX_ANSWER = 350  # tokens. A small model can repeat itself without end.


@cache
def _gemini(model: str, key: str):
    return ChatGoogleGenerativeAI(
        model=model, google_api_key=key, temperature=0, callbacks=_callbacks()
    )


@cache
def _ollama(model: str, url: str):
    # Kept, because a new client costs about two seconds on Windows. The default
    # context of Ollama is too small for the tool list plus a training sheet.
    return ChatOllama(
        model=model,
        base_url=url,
        temperature=0,
        num_ctx=8192,
        num_predict=MAX_ANSWER,
        callbacks=_callbacks(),
    )


def get_llm():
    """The configured chat model."""
    if settings.llm_provider == "gemini":
        return _gemini(settings.gemini_model, settings.gemini_api_key)
    return _ollama(settings.ollama_model, settings.ollama_base_url)
