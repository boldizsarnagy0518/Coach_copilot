"""The three lights under an answer."""

import pytest

from src.evidence import is_question, lights, numbers, used_rows
from src.training_sheet import week_in

ROWS = [
    {"ref": "K7", "last_ref": "Q7", "text": "Week 2, Monday, Squat, 4 sets x 5 reps, planned 95 kg, actual 95 kg"},
    {"ref": "T7", "last_ref": "Z7", "text": "Week 3, Monday, Squat, 4 sets x 5 reps, planned 100 kg, actual 97.5 kg"},
    {"ref": "T8", "last_ref": "Z8", "text": "Week 3, Monday, Bench press, 4 sets x 6 reps, planned 55 kg"},
]
SHEET = [{"kind": "sheet", "sheet": "C2B1", "lines": ROWS}]
TEXT = ["\n".join(r["text"] for r in ROWS)]


def states(question, answer, sources=SHEET, evidence=TEXT):
    return [light.passed for light in lights(question, answer, sources, evidence)]


def test_a_supported_answer_gets_three_white_lights():
    assert states("What did I squat in week 3?", "You did 4x5 with 97,5 kg.") == [True, True, True]


def test_an_invented_number_gets_a_red_light():
    result = lights("What did I squat in week 3?", "You lifted 112.5 kg.", SHEET, TEXT)
    assert result[2].passed is False and "112.5" in result[2].text


def test_wrong_rows_get_a_red_light():
    assert states("Mi volt a felhúzás az 5. héten?", "95 kg")[1] is False


def test_an_answer_without_data_is_marked():
    assert states("How heavy should I go?", "Take 200 kg.", [], []) == [False, None, None]


@pytest.mark.parametrize(
    "question,week",
    [("week 3", "3"), ("a 4. heti guggolás", "4"), ("a harmadik héten", "3"), ("the second week", "2"),
     ("3rd week", "3"), ("Mi lesz hétfőn?", ""), ("5 reps on Monday", "")],
)
def test_week_in_english_and_hungarian(question, week):
    assert week_in(question) == week


def test_only_rows_that_fit_are_shown_as_used():
    assert [r["ref"] for r in used_rows("Mennyit guggoltam a harmadik héten?", SHEET)] == ["T7"]
    assert len(used_rows("Show everything", SHEET)) == 3


def test_numbers_ignore_list_numbering_and_sheet_names():
    assert numbers("1. C2B1: 97,50 kg\n2. RPE 8") == ["97.5", "8"]


def test_only_a_greeting_has_no_lights():
    assert lights("Szia, jó reggelt!", "Szia!", [], []) == []
    assert lights("How do I brace?", "Breathe in.", [], [])[0].passed is False


def test_questions_with_and_without_a_question_mark():
    for text in ("How deep should I squat", "Milyen mélyre guggoljak", "And the bench?"):
        assert is_question(text), text
    for text in ("Thanks, that helps", "Köszi, holnap jövök", "Log squat 100 kg x 5 at RPE 8"):
        assert not is_question(text), text


def test_numbers_around_a_multiplication_sign():
    assert numbers("3x25kg + 1 x 1.25 kg") == ["3", "25", "1", "1.25"]
