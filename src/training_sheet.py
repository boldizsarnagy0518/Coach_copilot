"""Turns a coach's training sheet into lines that name their own cells.

Layout: weeks side by side, days below each other. Every week has the same
columns, with a header row for each day (Hungarian or English labels).
"""

import re
import unicodedata
from dataclasses import dataclass, field

LABELS = {
    "gyakorlat": "exercise",
    "exercise": "exercise",
    "sor": "sets",
    "sets": "sets",
    "ism": "reps",
    "reps": "reps",
    "suly": "weight",
    "weight": "weight",
    "rpe": "rpe",
    "teny": "actual",
    "actual": "actual",
    "megjegyzes": "note",
    "note": "note",
    "notes": "note",
}
FIELDS = ("sets", "reps", "weight", "rpe", "actual", "note")
DAYS = {
    "hetfo": "Monday",
    "kedd": "Tuesday",
    "szerda": "Wednesday",
    "csutortok": "Thursday",
    "pentek": "Friday",
    "szombat": "Saturday",
    "vasarnap": "Sunday",
}
DAYS |= {day.lower(): day for day in DAYS.values()}
# The first name is the competition lift as it is written in the sheet and the log.
LIFTS = [
    ("squat", "guggol"),
    ("bench press", "bench", "fekvenyom", "fekve"),
    ("deadlift", "felhuz"),
]
_WEEK = re.compile(r"(?:week|het)\s*(\d+)|(\d+)\.?\s*(?:week|het)\b")


def plain(text: str) -> str:
    """Lower case, without accents and full stops at the end."""
    text = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode()
    return text.lower().strip().rstrip(".:")


ORDINALS = {
    word: number
    for number, words in enumerate(
        ("first elso", "second masodik", "third harmadik", "fourth negyedik", "fifth otodik", "sixth hatodik"), 1
    )
    for word in words.split()
}
_ORDINAL_WEEK = re.compile(rf"\b({'|'.join(ORDINALS)})\s+(?:week|het)")
_NUMBER_WEEK = re.compile(r"\bweek\s*(\d+)|(\d+)(?:\.|st|nd|rd|th)?\s*(?:week|het(?!fo))")


def week_in(text: str) -> str:
    """The week that a question or a tool input names, in English or Hungarian."""
    text = plain(text)
    if match := _NUMBER_WEEK.search(text):
        return match.group(1) or match.group(2)
    if match := _ORDINAL_WEEK.search(text):
        return str(ORDINALS[match.group(1)])
    return ""


def cell_ref(row: int, col: int) -> str:
    """(12, 11) -> 'K12'. Both numbers start at 1."""
    letters = ""
    while col:
        col, rest = divmod(col - 1, 26)
        letters = chr(65 + rest) + letters
    return f"{letters}{row}"


def cell_position(ref: str) -> tuple[int, int]:
    """'K12' -> (12, 11)."""
    letters, row = re.fullmatch(r"([A-Z]+)(\d+)", ref).groups()
    col = 0
    for letter in letters:
        col = col * 26 + ord(letter) - 64
    return int(row), col


@dataclass
class Entry:
    """One exercise on one day of one week."""

    row: int
    col: int
    exercise: str
    week: str = ""
    day: str = ""
    values: dict[str, str] = field(default_factory=dict)
    columns: dict[str, int] = field(default_factory=dict)

    @property
    def ref(self) -> str:
        return cell_ref(self.row, self.col)

    def cell(self, name: str) -> str:
        return cell_ref(self.row, self.columns[name])

    def text(self) -> str:
        v = self.values
        parts = [f"Week {self.week}" if self.week else "", self.day, self.exercise]
        if v.get("sets") or v.get("reps"):
            parts.append(f"{v.get('sets') or '?'} sets x {v.get('reps') or '?'} reps")
        for name, label, unit in (
            ("weight", "planned", " kg"),
            ("actual", "actual", " kg"),
            ("rpe", "RPE", ""),
            ("note", "note:", ""),
        ):
            if v.get(name):
                number = re.fullmatch(r"[\d.,]+", v[name])
                parts.append(f"{label} {v[name]}{unit if number else ''}")
        return ", ".join(p for p in parts if p)


def parse(grid: list[list[str]]) -> list[Entry]:
    """All exercises of a sheet. Empty when the sheet has a different layout."""
    keys = [[plain(c) for c in row] for row in grid]
    headers = [r for r, row in enumerate(keys) if any(LABELS.get(c) == "exercise" for c in row)]
    entries = []
    for n, top in enumerate(headers):
        bottom = headers[n + 1] if n + 1 < len(headers) else len(grid)
        starts = [c for c, key in enumerate(keys[top]) if LABELS.get(key) == "exercise"]
        for i, start in enumerate(starts):
            end = starts[i + 1] if i + 1 < len(starts) else len(keys[top])
            columns = {
                LABELS[keys[top][c]]: c for c in range(start + 1, end) if keys[top][c] in LABELS
            }
            left = starts[i - 1] + 1 if i else 0
            week = _nearest_week(keys, top, max(left, start - 1), end)
            day = _day(keys, top, bottom, start, end)
            for r in range(top + 1, bottom):
                name = grid[r][start].strip() if start < len(grid[r]) else ""
                if not name or plain(name) in DAYS or _WEEK.search(plain(name)):
                    continue
                values = {
                    k: grid[r][c].strip() for k, c in columns.items() if c < len(grid[r])
                }
                if not any(values.values()):
                    continue
                entries.append(
                    Entry(
                        row=r + 1,
                        col=start + 1,
                        exercise=name,
                        week=week,
                        day=day,
                        values=values,
                        columns={k: c + 1 for k, c in columns.items()},
                    )
                )
    return entries


def _nearest_week(keys, top, left, right) -> str:
    for r in range(top, -1, -1):
        for key in keys[r][left:right]:
            if match := _WEEK.search(key):
                return match.group(1) or match.group(2)
    return ""


def _day(keys, top, bottom, start, end) -> str:
    # The day name is above the header row or in the merged cell left of the exercises.
    for r in range(top, max(top - 3, -1), -1):
        for key in keys[r][start:end]:
            if key in DAYS:
                return DAYS[key]
    if start:
        for r in range(max(top - 1, 0), bottom):
            if start - 1 < len(keys[r]) and keys[r][start - 1] in DAYS:
                return DAYS[keys[r][start - 1]]
    return ""


def lift_name(exercise: str) -> str:
    """'Guggolás' or 'bench' -> the name of the competition lift. Other names stay the same."""
    name = plain(exercise)
    for lift, *others in LIFTS:
        if name == lift or name in others or any(name.startswith(o) and " " not in name for o in others):
            return lift
    return name


def select(entries: list[Entry], exercise: str = "", week: str = "") -> list[Entry]:
    """Entries of one exercise and one week. 'latest' is the last week with a result."""
    if wanted := lift_name(exercise):
        exact = [e for e in entries if lift_name(e.exercise) == wanted]
        partly = [e for e in entries if wanted in plain(e.exercise)]
        lifts = [group for group in LIFTS if any(name in wanted for name in group)]
        same_lift = [e for e in entries if any(n in plain(e.exercise) for g in lifts for n in g)]
        entries = exact or partly or same_lift
    if week := plain(week):
        number = re.search(r"\d+", week)
        if number:
            week = number.group()
        elif week in ORDINALS or week_in(week):
            week = week_in(week) or str(ORDINALS[week])
        else:  # latest, last, legutóbbi
            done = [int(e.week) for e in entries if e.values.get("actual") and e.week]
            week = str(max(done, default=""))
        entries = [e for e in entries if e.week == week] if week else entries
    return entries
