"""Compares an answer with the data it came from. Plain code, no model.

The result is one neutral line under the answer. It says what was compared and
never that the answer is right, because this code cannot know that.
"""

import re

from src.training_sheet import LIFTS, plain, week_in

# Messages with only these words need no check.
GREETING = set(
    """hi hey hello there coach greetings good morning afternoon evening night thanks thank you
    thx very much that helps a lot bye goodbye ok okay great cool
    szia sziasztok hello hali udv jo reggelt napot estet ejszakat edzo
    koszi koszonom koszonjuk szepen nagyon rendben szuper viszlat
    how are you hogy vagy""".split()
)
QUESTION_WORDS = set(
    """how what why when where which who should can explain
    hogy hogyan mi mit miert mikor hol hova melyik milyen mekkora mennyi hany lehet kell magyarazd""".split()
)

# English verbs count only at the start of a clause, because "log" and "set" are nouns too.
WRITE_VERBS = set("log save set change write record update enter put add".split())
WRITE_VERBS_HU = set("ird mentsd rogzitsd allitsd modositsd valtoztasd javitsd naplozd jegyezd".split())


def is_greeting(text: str) -> bool:
    return set(re.findall(r"[a-z]+", plain(text))) <= GREETING


def is_question(text: str) -> bool:
    first = (re.findall(r"[a-z]+", plain(text)) or [""])[0]
    return ("?" in text or first in QUESTION_WORDS) and not is_greeting(text)


def is_hungarian(text: str) -> bool:
    words = r"\b(az|kell|mennyi|mekkora|milyen|hany|suly\w*|becsult|ismetles\w*)\b"
    return bool(re.search(r"[áéíóöőúüű]", text.lower()) or re.search(words, plain(text)))


def is_write_request(text: str) -> bool:
    """The user wants something saved: "Log squat ...", "... Save it.", "..., írd be"."""
    if is_question(text):
        return False
    clauses = [re.findall(r"[a-z]+", part) for part in re.split(r"[.,;:!]\s", plain(text))]
    starts = {next((word for word in words if word not in ("please", "and", "now")), "") for words in clauses}
    return bool(starts & WRITE_VERBS or set(sum(clauses, [])) & WRITE_VERBS_HU)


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
    week, lifts = week_in(question), asked_lifts(question)
    return [r for r in rows if fits(r, week, lifts)] or rows


def numbers(text: str) -> list[str]:
    text = re.sub(r"(?m)^\s*\d+[.)]\s", " ", text)  # numbering of a list
    text = re.sub(r"(?<=\d)x(?=\d)", " ", text)  # 3x25
    found = re.findall(r"(?<![\w.,])\d+(?:[.,]\d+)?", text)
    return list(dict.fromkeys(f"{float(n.replace(',', '.')):g}" for n in found))


def count(things: list, name: str) -> list[str]:
    return [f"{len(things)} {name}{'s' if len(things) != 1 else ''}"] if things else []


def source_text(source: dict) -> str:
    if source["kind"] == "sheet":
        return "\n".join(line["text"] for line in source["lines"])
    return f"{source.get('title', '')} {source.get('place', '')} {source['text']}"


def source_line(question: str, answer: str, sources: list[dict], proposed: bool = False) -> str:
    """What the code compared, for example "Sources: 4 cells · numbers found in the sheet · not checked: ..."."""
    if not sources and (proposed or is_greeting(question)):
        return ""
    cells = used_rows(question, sources)
    passages = [s for s in sources if s["kind"] not in ("sheet", "tool")]
    tools = list(dict.fromkeys(s["title"] for s in sources if s["kind"] == "tool"))
    names = [*count(cells, "cell"), *count(passages, "passage"), *tools]
    parts = [f"Sources: {', '.join(names) or 'none, the model answered without your data'}"]

    week, lifts = week_in(question), asked_lifts(question)
    if cells and not any(fits(c, week, lifts) for c in cells):
        parts.append("none of them fits the week and lift in the question")

    place = "sheet" if len(names) == 1 and cells else "source" if len(names) == 1 else "sources"
    in_answer = numbers(answer)
    in_sources = set(numbers("\n".join(map(source_text, sources))))
    in_question = set(numbers(question))
    unknown = [n for n in in_answer if n not in in_sources | in_question]
    if not in_answer:
        parts.append("no numbers in the answer")
    elif not sources:
        parts.append("numbers not checked")
    elif unknown:
        parts.append(f"not found in the {place}: {', '.join(unknown)}")
    elif set(in_answer) <= in_sources:
        parts.append(f"numbers found in the {place}")
    else:
        parts.append(f"numbers found in the {place} or in your question")
    return " · ".join([*parts, "not checked: the answer and the advice itself"])
