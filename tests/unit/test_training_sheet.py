"""Reading the coach's layout: weeks side by side, days below each other."""

from src.tools.sheets import read_training_sheet
from src.training_sheet import cell_ref, lift_name, parse, select
from tests.conftest import ANNA, as_athlete

H = ["Gyakorlat", "Sor.", "Ism.", "Súly", "RPE", "Tény", "Megjegyzés"]
GRID = [
    ["Name", "Example"],
    ["", "Week 1", "", "", "", "", "", "", "", "Week 2"],
    ["Hétfő", *H, "Hétfő", *H],
    ["", "Squat", "4", "5", "100", "7", "102.5", "", "", "Squat", "4", "5", "105", "8", "", "belt"],
    ["", "Bench press", "3", "8", "60", "7", "60", "", "", "Bench press", "3", "8", "62.5", "7", "", ""],
    ["Csütörtök", *H, "Csütörtök", *H],
    ["", "Deadlift", "1", "3", "150", "8", "", "", "", "Deadlift", "1", "3", "155", "8", "", ""],
]


def test_every_entry_knows_its_week_day_and_cells():
    entries = parse(GRID)
    assert [(e.ref, e.week, e.day, e.exercise) for e in entries] == [
        ("B4", "1", "Monday", "Squat"),
        ("B5", "1", "Monday", "Bench press"),
        ("J4", "2", "Monday", "Squat"),
        ("J5", "2", "Monday", "Bench press"),
        ("B7", "1", "Thursday", "Deadlift"),
        ("J7", "2", "Thursday", "Deadlift"),
    ]
    squat = entries[2]
    assert squat.cell("actual") == "O4"
    assert squat.text() == "Week 2, Monday, Squat, 4 sets x 5 reps, planned 105 kg, RPE 8, note: belt"


def test_select_by_exercise_in_both_languages_and_by_week():
    entries = parse(GRID)
    assert [e.ref for e in select(entries, "guggolás")] == ["B4", "J4"]
    assert [e.ref for e in select(entries, "back squat", "2")] == ["J4"]
    assert [e.ref for e in select(entries, "", "latest")] == ["B4", "B5", "B7"]
    for week in ("2", "week2", "Week 2", "második", "a második hét", "second"):
        assert [e.ref for e in select(entries, "squat", week)] == ["J4"], week


def test_other_layouts_are_left_to_the_raw_view():
    assert parse([["Squat", "101"], ["Bench", "51"]]) == []


def test_cell_names():
    assert [cell_ref(1, c) for c in (1, 26, 27, 52, 53)] == ["A1", "Z1", "AA1", "AZ1", "BA1"]


def test_tool_returns_the_rows_it_used(two_athletes):
    two_athletes[ANNA].sheet1.rows = [list(r) for r in GRID]
    call = {"name": "read_training_sheet", "args": {"exercise": "squat"}, "id": "1", "type": "tool_call"}
    message = read_training_sheet.invoke(call, config=as_athlete(ANNA))
    assert "[J4] Week 2, Monday, Squat" in message.content and "Deadlift" not in message.content
    source = message.artifact["sources"][0]
    assert source["sheet"] == "C1B1" and [x["ref"] for x in source["lines"]] == ["B4", "J4"]


def test_the_main_lift_wins_over_its_variations():
    grid = [list(r) for r in GRID] + [["", "Pause squat", "3", "3", "80", "7", ""]]
    entries = parse(grid)
    assert {e.exercise for e in select(entries, "squat")} == {"Squat"}
    assert {e.exercise for e in select(entries, "guggolás")} == {"Squat"}
    assert {e.exercise for e in select(entries, "pause squat")} == {"Pause squat"}


def test_hungarian_lift_names_are_the_same_lift():
    names = ["Guggolás", "bench", "Fekvenyomás", "felhúzás", "Front squat"]
    assert [lift_name(n) for n in names] == ["squat", "bench press", "bench press", "deadlift", "front squat"]
