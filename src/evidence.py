"""Checks an answer against the data it came from. Plain code, no model.

The result is shown like the three referee lights at a meet: white for passed,
red for failed, off when there was nothing to check. The lights are about the
source of an answer. They do not judge coaching advice.
"""

import re
from dataclasses import dataclass

from src.training_sheet import LIFTS, plain

ORDINALS = {
    word: number
    for number, words in enumerate(
        ("first elso", "second masodik", "third harmadik", "fourth negyedik", "fifth otodik", "sixth hatodik"), 1
    )
    for word in words.split()
}
_ORDINAL_WEEK = re.compile(rf"\b({'|'.join(ORDINALS)})\s+(?:week|het)")
_NUMBER_WEEK = re.compile(r"\bweek\s*(\d+)|(\d+)(?:\.|st|nd|rd|th)?\s*(?:week|het(?!fo))")

# Messages with only these words need no check.
GREETING = set(
    """hi hey hello there coach greetings good morning afternoon evening night thanks thank you
    thx very much bye goodbye ok okay great cool
    szia sziasztok hello hali udv jo reggelt napot estet ejszakat edzo
    koszi koszonom koszonjuk szepen nagyon rendben szuper viszlat""".split()
)


@dataclass
class Light:
    name: str
    passed: bool | None  # None: nothing to check
    text: str


def asked_week(question: str) -> str:
    text = plain(question)
    if match := _NUMBER_WEEK.search(text):
        return match.group(1) or match.group(2)
    if match := _ORDINAL_WEEK.search(text):
        return str(ORDINALS[match.group(1)])
    return ""


def asked_lifts(question: str) -> list[tuple[str, ...]]:
    text = plain(question)
    return [names for names in LIFTS if any(name in text for name in names)]


def fits(line: dict, week: str, lifts: list[tuple[str, ...]]) -> bool:
    text = plain(line["text"])
    return (not week or f"week {week}," in text) and (
        not lifts or any(name in text for names in lifts for name in names)
    )


def used_rows(question: str, sources: list[dict]) -> list[dict]:
    """Sheet rows behind the answer: those that fit the question, or else all that were read."""
    rows = [
        {**line, "sheet": s["sheet"]} for s in sources if s["kind"] == "sheet" for line in s["lines"]
    ]
    rows = list({(r["sheet"], r["ref"]): r for r in rows}.values())
    week, lifts = asked_week(question), asked_lifts(question)
    return [r for r in rows if fits(r, week, lifts)] or rows


def numbers(text: str) -> list[str]:
    text = re.sub(r"(?m)^\s*\d+[.)]\s", " ", text)  # numbering of a list
    found = re.findall(r"(?<![\w.,])\d+(?:[.,]\d+)?", text)
    return list(dict.fromkeys(f"{float(n.replace(',', '.')):g}" for n in found))


def lights(question: str, answer: str, sources: list[dict], evidence: list[str]) -> list[Light]:
    if not sources and set(re.findall(r"[a-z]+", plain(question))) <= GREETING:
        return []
    if sources:
        source = Light("Source", True, "The answer is based on the data below.")
    else:
        source = Light("Source", False, "The model answered without your data.")

    week, lifts = asked_week(question), asked_lifts(question)
    read = [line for s in sources if s["kind"] == "sheet" for line in s["lines"]]
    if not read or not (week or lifts):
        rows = Light("Rows", None, "No week or lift to compare with sheet rows.")
    else:
        good = sum(fits(line, week, lifts) for line in read)
        text = f"{good} of the {len(read)} rows that were read fit the question."
        rows = Light("Rows", good > 0, text)

    known = set(numbers("\n".join([question, *evidence])))
    in_answer = numbers(answer)
    unknown = [n for n in in_answer if n not in known]
    if not in_answer:
        check = Light("Numbers", None, "The answer has no numbers.")
    elif not evidence:
        check = Light("Numbers", None, "There is no source to compare the numbers with.")
    elif unknown:
        check = Light("Numbers", False, f"Not in the source: {', '.join(unknown)}. Check before you use it.")
    else:
        check = Light("Numbers", True, "Every number in the answer is in the source.")
    return [source, rows, check]
