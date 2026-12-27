"""Prompt texts."""

from functools import cache
from pathlib import Path


@cache
def load_prompt(name: str) -> str:
    """Text of src/prompts/<name>.txt."""
    return (Path(__file__).parent / f"{name}.txt").read_text(encoding="utf-8")


SYSTEM_PROMPT = load_prompt("system")
# For chats in which the user wrote "RPE".
RPE_CHART_PROMPT = SYSTEM_PROMPT.replace(
    "- Estimated max, IPF GL points, plates: the calculator tools\n",
    "- Estimated max from a set (becsült maximum), IPF GL points, plates: the calculator tools\n"
    "- Which weight to use for some reps at an RPE, from a known max (mekkora súly, ha az 1RM ...): calculate_training_weight\n",
)
