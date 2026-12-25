"""Asks the questions with the configured model and writes RESULTS.md.

uv run python -m evals.run            the 32 test questions, athlete Max Sample
uv run python -m evals.run tuning     the 32 questions used while the prompt was written, Vera Example
uv run python -m evals.run bench      only test questions that contain "bench", no file is written

A run takes about 10 minutes with a CPU. Every question goes through the real app code with
the demo data. It passes when the model used an expected tool and the answer has the
expected facts. The check is a plain text comparison, so read the answers too.
"""

import asyncio
import json
import platform
import sys
import time
from datetime import date
from pathlib import Path

from src import demo
from src.agent.runner import chat
from src.config import settings
from src.evidence import lights
from src.rag import index_base_knowledge
from src.training_sheet import plain

FOLDER = Path(__file__).parent


def has(answer: str, fact: str) -> bool:
    text = plain(answer).replace(",", ".")
    return any(plain(option) in text for option in fact.split("|"))


def judge(x: dict, reply) -> tuple[bool, bool]:
    """(right tool, right answer)"""
    if x["route"] == "small_talk":
        return not reply.tools, bool(reply.answer.strip())
    if "update" in x:
        found = [[u["cell"], u["new"].replace(",", ".")] for u in reply.updates]
        return "update_training_cell" in reply.tools, x["update"] in found
    facts = all(has(reply.answer, fact) for fact in x.get("must", []))
    if x["route"] == "question":
        titles = [s.get("title", "") for s in reply.sources]
        found = "search_knowledge" in reply.tools and any(x["source"] in t for t in titles)
        return found, facts
    return bool(set(x["tools"]) & set(reply.tools)), facts


async def main(only: str) -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    demo.prepare()
    index_base_knowledge()
    tuning = only == "tuning"
    only = (sys.argv[2] if len(sys.argv) > 2 else "") if tuning else only
    athlete = demo.VERA if tuning else demo.MAX
    file = FOLDER / ("tuning.jsonl" if tuning else "questions.jsonl")
    lines = file.read_text(encoding="utf-8").splitlines()
    questions = [x for x in map(json.loads, lines) if only.lower() in f"{x['q']} {x['route']}".lower()]
    rows, counts = [], {"en": [0, 0, 0], "hu": [0, 0, 0]}
    red_wrong = red_right = right = 0
    for x in questions:
        started = time.monotonic()
        reply = await chat(x["q"], athlete=athlete)
        seconds = time.monotonic() - started
        tool_ok, answer_ok = judge(x, reply)
        lamps = lights(x["q"], reply.answer, reply.sources, reply.evidence)
        colours = "".join({True: "W", False: "R", None: "-"}[lamp.passed] for lamp in lamps)
        passed = tool_ok and answer_ok
        right += passed
        red_right += passed and "R" in colours
        red_wrong += not passed and "R" in colours
        count = counts[x["lang"]]
        count[0] += 1
        count[1] += tool_ok
        count[2] += passed
        answer = " ".join(reply.answer.split()).replace("|", "/")
        rows.append(
            f"| {'pass' if passed else '**fail**'} | {x['q']} | {', '.join(reply.tools) or 'none'} "
            f"| {answer[:220]}{'…' if len(answer) > 220 else ''} | {colours} | {seconds:.0f} |"
        )
        print(rows[-1], flush=True)

    total = len(questions)
    summary = [
        "| | Questions | Right tool | Right tool and answer |",
        "| --- | --- | --- | --- |",
        *(f"| {name} | {c[0]} | {c[1]} | {c[2]} |" for name, c in (("English", counts["en"]), ("Hungarian", counts["hu"]))),
        f"| **Total** | {total} | {counts['en'][1] + counts['hu'][1]} | {right} |",
    ]
    model = settings.ollama_model if settings.llm_provider == "ollama" else settings.gemini_model
    text = "\n".join(
        [
            "# Results",
            "",
            f"Model `{model}`, {date.today()}, {platform.system()} {platform.release()}, no GPU. "
            "Written by `evals/run.py`, answers are not edited.",
            "",
            *summary,
            "",
            f"A red light was on for {red_wrong} of the {total - right} failed answers and for {red_right} of the {right} good ones.",
            "",
            "Lights: source, rows, numbers. W is white, R is red, - means nothing to check.",
            "",
            "| Result | Question | Tools | Answer | Lights | Seconds |",
            "| --- | --- | --- | --- | --- | --- |",
            *rows,
            "",
        ]
    )
    print("\n".join(summary))
    if not only and not tuning:
        (FOLDER / "RESULTS.md").write_text(text, encoding="utf-8")


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else ""))
