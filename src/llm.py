"""Chat models. Every step gets its model here, so one setting switches all of them."""

import os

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


def uses_gemini() -> bool:
    return settings.llm_provider == "gemini" and bool(settings.gemini_api_key)


def get_llm():
    """Main model: answers and tool calls."""
    if uses_gemini():
        return ChatGoogleGenerativeAI(
            model=settings.gemini_model,
            google_api_key=settings.gemini_api_key,
            callbacks=_callbacks(),
        )
    return ChatOllama(
        model=settings.ollama_model,
        base_url=settings.ollama_base_url,
        temperature=0,
        # The default context is too small for the tool list plus a training sheet.
        num_ctx=8192,
        callbacks=_callbacks(),
    )


def get_fast_llm():
    """Small model: short decisions and greetings."""
    if uses_gemini():
        return ChatGoogleGenerativeAI(
            model=settings.gemini_fast_model,
            google_api_key=settings.gemini_api_key,
            temperature=0,
            callbacks=_callbacks(),
        )
    return ChatOllama(
        model=settings.ollama_fast_model,
        base_url=settings.ollama_base_url,
        temperature=0,
        callbacks=_callbacks(),
    )


def ask(schema, prompt: str):
    """Ask the small model for an answer in a fixed form, with any provider."""
    return get_fast_llm().with_structured_output(schema).invoke(prompt)
