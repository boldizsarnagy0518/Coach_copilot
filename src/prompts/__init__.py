"""Prompt texts."""

from functools import cache
from pathlib import Path


@cache
def load_prompt(name: str) -> str:
    """Text of src/prompts/<name>.txt."""
    return (Path(__file__).parent / f"{name}.txt").read_text(encoding="utf-8")


SYSTEM_PROMPT = load_prompt("system")
