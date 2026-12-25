"""One confirm card for the sheet, the RPE log and the meet results."""

from src.app import WRITERS, card_text

UPDATES = {
    "sheet": {"sheet": "C1B1", "cell": "E3", "label": "Week 1, Squat", "old": "", "new": "105"},
    "rpe": {"exercise": "squat", "weight": 102.5, "reps": 5, "rpe": 8, "notes": "felt good"},
    "meet": {"name": "Open", "date": "2025-06-15", "weight_class": "83kg", "place": 1, "notes": "",
             "squat": 200, "bench": 140, "deadlift": 240},
}


def test_every_kind_has_a_card_and_a_writer():
    assert set(WRITERS) == set(UPDATES)
    cards = {kind: card_text({"kind": kind, **update}) for kind, update in UPDATES.items()}
    assert cards["sheet"] == ("Change C1B1 E3?", "Week 1, Squat", "empty → 105", "Write to the sheet")
    assert cards["rpe"][1:] == ("felt good", "Squat 102.5 kg x 5 @ RPE 8", "Write to the log")
    assert cards["meet"][1] == "Open, 2025-06-15, 83kg, place 1" and "total 580 kg" in cards["meet"][2]
