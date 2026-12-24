"""Demo mode: two fictional athletes, without Google credentials.

`uv run coach-demo` starts the normal app. Only the data is different: the
spreadsheets live in memory, and the training log is a new file on every start.
Answers still come from the configured language model.
"""

import json
from datetime import datetime, timedelta
from pathlib import Path

import duckdb

from src.config import settings
from src.training_sheet import cell_position

DEMO_FOLDER = Path(".demo")
VERA, MAX = "Vera Example", "Max Sample"
HEADER = ["Gyakorlat", "Sor.", "Ism.", "Súly", "RPE", "Tény", "Megjegyzés"]


class DemoWorksheet:
    """The part of a gspread worksheet that the app uses."""

    def __init__(self, title: str, rows: list[list[str]]):
        self.title, self.rows = title, [list(r) for r in rows]

    def get_all_values(self) -> list[list[str]]:
        return [list(r) for r in self.rows]

    def acell(self, ref: str):
        row, col = cell_position(ref)
        inside = row <= len(self.rows) and col <= len(self.rows[row - 1])
        return type("Cell", (), {"value": self.rows[row - 1][col - 1] if inside else None})

    def update_acell(self, ref: str, value: str) -> None:
        row, col = cell_position(ref)
        while len(self.rows) < row:
            self.rows.append([])
        line = self.rows[row - 1]
        line.extend([""] * (col - len(line)))
        line[col - 1] = value


class DemoSpreadsheet:
    def __init__(self, title: str, tabs: dict[str, list[list[str]]]):
        self.title, self.id = title, f"demo-{title}"
        self.tabs = [DemoWorksheet(name, rows) for name, rows in tabs.items()]

    def worksheets(self) -> list[DemoWorksheet]:
        return self.tabs

    def worksheet(self, title: str) -> DemoWorksheet:
        return next(t for t in self.tabs if t.title == title)


class DemoClient:
    def __init__(self, spreadsheets: list[DemoSpreadsheet]):
        self.spreadsheets = spreadsheets

    def openall(self, title: str | None = None) -> list[DemoSpreadsheet]:
        return [s for s in self.spreadsheets if title is None or s.title == title]


def block(name: str, period: str, days: dict[str, list[tuple]]) -> list[list[str]]:
    """A tab in the coach's layout: weeks side by side, days below each other.

    An exercise is (name, sets, reps, [(planned, rpe, actual, note) for every week]).
    """
    weeks = len(next(iter(days.values()))[0][3])
    rows = [["Name", name], ["Dátum", period], ["Note", "Fictional demo data"], []]
    rows.append([c for w in range(weeks) for c in ("", f"Week {w + 1}", *[""] * 7)])
    for day, exercises in days.items():
        rows.append([c for _ in range(weeks) for c in (day, *HEADER, "")])
        for exercise, sets, reps, plan in exercises:
            row = []
            for planned, rpe, actual, note in plan:
                row += ["", exercise, sets, reps, planned, rpe, actual, note, ""]
            rows.append([str(c) for c in row])
        rows.append([])
    return rows


def spreadsheets() -> list[DemoSpreadsheet]:
    """New copies, so every start of the demo begins with the same data."""
    vera_now = {
        "Hétfő": [
            ("Squat", 4, 5, [(90, 7, 90, ""), (95, 7.5, 95, ""), (100, 8, 97.5, "soft brace on set 4"), (102.5, 8, "", "")]),
            ("Bench press", 4, 6, [(50, 7, 50, ""), (52.5, 7.5, 52.5, ""), (55, 8, 55, "long pause"), (57.5, 8, "", "")]),
        ],
        "Szerda": [
            ("Deadlift", 3, 4, [(115, 7, 115, ""), (120, 7.5, 120, ""), (125, 8, 125, "grip slipped"), (130, 8.5, "", "")]),
            ("Romanian deadlift", 3, 8, [(75, 7, 75, ""), (77.5, 7, 77.5, ""), (80, 7.5, 80, ""), (80, 7.5, "", "")]),
        ],
        "Péntek": [
            ("Pause squat", 3, 3, [(77.5, 7, 77.5, ""), (80, 7, 80, ""), (82.5, 7.5, 82.5, ""), (85, 8, "", "")]),
            ("Close-grip bench press", 3, 8, [(42.5, 7, 42.5, ""), (45, 7.5, 45, ""), (45, 7.5, 47.5, "felt easy"), (47.5, 8, "", "")]),
        ],
    }
    vera_before = {
        "Hétfő": [("Squat", 4, 8, [(80, 7, 80, ""), (82.5, 7, 82.5, ""), (85, 7.5, 85, ""), (75, 6, 75, "light week")])],
        "Szerda": [("Deadlift", 3, 6, [(105, 7, 105, ""), (107.5, 7, 107.5, ""), (110, 7.5, 110, ""), (95, 6, 95, "light week")])],
        "Péntek": [("Bench press", 4, 8, [(45, 7, 45, ""), (47.5, 7, 47.5, ""), (50, 7.5, 50, ""), (42.5, 6, 42.5, "light week")])],
    }
    max_now = {
        "Kedd": [
            ("Squat", 5, 3, [(180, 7.5, 180, ""), (187.5, 8, 187.5, ""), (195, 8.5, 190, "knee felt stiff"), (170, 7, "", "")]),
            ("Bench press", 5, 4, [(120, 7.5, 120, ""), (125, 8, 125, ""), (130, 8.5, 127.5, "last rep slow"), (115, 7, "", "")]),
        ],
        "Csütörtök": [
            ("Deadlift", 4, 3, [(210, 7.5, 210, ""), (220, 8, 220, ""), (230, 8.5, 230, "good speed"), (200, 7, "", "")]),
            ("Barbell row", 4, 8, [(80, 7, 80, ""), (82.5, 7, 82.5, ""), (85, 7.5, 85, ""), (80, 7, "", "")]),
        ],
        "Szombat": [
            ("Front squat", 3, 4, [(130, 7, 130, ""), (135, 7.5, 135, ""), (140, 8, 140, ""), (120, 7, "", "")]),
            ("Bench press", 3, 6, [(105, 7, 105, ""), (110, 7.5, 110, ""), (112.5, 8, 112.5, ""), (100, 7, "", "")]),
        ],
    }
    return [
        DemoSpreadsheet(
            VERA,
            {
                "C1B2": block(VERA, "Block 2, volume", vera_before),
                "C2B1": block(VERA, "Block 1, strength", vera_now),
            },
        ),
        DemoSpreadsheet(MAX, {"C4B2": block(MAX, "Block 2, strength", max_now)}),
    ]


def seed_log(path: Path) -> None:
    """A new training log with invented sets and competitions that do not exist."""
    from src.tools.meet_tracker import _get_db_connection as meets
    from src.tools.rpe_logger import _get_db_connection as rpe_log

    path.unlink(missing_ok=True)
    rpe_log().close()
    meets().close()
    now = datetime.now()
    sets = [
        (VERA, 6, "squat", 95, 5, 7.5, ""),
        (VERA, 4, "deadlift", 120, 4, 8, "belt on"),
        (VERA, 3, "squat", 97.5, 5, 9, "soft brace on set 4"),
        (VERA, 2, "bench press", 55, 6, 8, ""),
        (MAX, 5, "squat", 190, 3, 9, "knee felt stiff"),
        (MAX, 3, "deadlift", 230, 3, 8.5, ""),
        (MAX, 1, "bench press", 127.5, 4, 9, "last rep slow"),
    ]
    results = [
        (VERA, 500, "Fictional Spring Open", "63kg", 105, 57.5, 130, 4),
        (VERA, 170, "Fictional City Cup", "63kg", 112.5, 60, 140, 2),
        (MAX, 420, "Fictional Winter Meet", "93kg", 205, 140, 245, 3),
        (MAX, 140, "Fictional River Classic", "93kg", 215, 137.5, 255, 1),
    ]
    with duckdb.connect(str(path)) as conn:
        conn.executemany(
            "INSERT INTO rpe_logs (athlete, timestamp, exercise, weight, reps, rpe, notes) VALUES (?, ?, ?, ?, ?, ?, ?)",
            [(a, now - timedelta(days=d), *rest) for a, d, *rest in sets],
        )
        conn.executemany(
            "INSERT INTO meet_results (athlete, meet_date, meet_name, weight_class, squat, bench, deadlift, total, place)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (a, (now - timedelta(days=d)).date(), name, wc, s, b, dl, s + b + dl, place)
                for a, d, name, wc, s, b, dl, place in results
            ],
        )


def prepare(folder: Path = DEMO_FOLDER) -> None:
    """Point the app to the demo data. Real sheets, logs and PINs are not touched."""
    from src.tools import sheets

    folder.mkdir(exist_ok=True)
    settings.demo = True
    settings.athlete_pins = json.dumps({VERA: "demo", MAX: "demo"})
    settings.duckdb_path = folder / "log.duckdb"
    settings.chroma_persist_directory = folder / "chroma"
    settings.knowledge_directory = Path("data/demo")
    client = DemoClient(spreadsheets())
    sheets._get_client = lambda: client
    seed_log(settings.duckdb_path)


def run() -> None:
    prepare()
    from src.app import run as run_app

    run_app()


if __name__ == "__main__":
    run()
