"""The neutral line under an answer."""

import pytest

from src.evidence import is_hungarian, is_question, is_write_request, numbers, source_line, used_rows
from src.training_sheet import week_in

ROWS = [
    {"ref": "K7", "last_ref": "Q7", "text": "Week 2, Monday, Squat, 4 sets x 5 reps, planned 95 kg, actual 95 kg"},
    {"ref": "T7", "last_ref": "Z7", "text": "Week 3, Monday, Squat, 4 sets x 5 reps, planned 100 kg, actual 97.5 kg"},
    {"ref": "T8", "last_ref": "Z8", "text": "Week 3, Monday, Bench press, 4 sets x 6 reps, planned 55 kg"},
]
SHEET = [{"kind": "sheet", "sheet": "C2B1", "lines": ROWS}]
NOT_CHECKED = "not checked: the answer and the advice itself"


def line(question, answer, sources=SHEET, **more):
    return source_line(question, answer, sources, **more)


def test_the_line_says_what_was_compared_and_what_was_not():
    assert line("What did I squat in week 3?", "You did 4x5 with 97,5 kg.") == (
        f"Sources: 1 cell · numbers found in the sheet · {NOT_CHECKED}"
    )


def test_an_invented_number_is_named():
    assert "not found in the sheet: 112.5" in line("What did I squat in week 3?", "You lifted 112.5 kg.")


def test_a_number_that_only_the_user_wrote_is_not_a_number_from_the_sheet():
    text = line("Set my week 3 squat to 105", "Proposed: 105 kg.")
    assert "numbers found in the sheet or in your question" in text


def test_rows_for_another_week_are_reported():
    text = line("Mi volt a felhúzás az 5. héten?", "95 kg")
    assert "Sources: 3 cells · none of them fits the week and lift in the question" in text


def test_an_answer_without_data_says_so():
    text = line("How heavy should I go?", "Take 200 kg.", [])
    assert text == f"Sources: none, the model answered without your data · numbers not checked · {NOT_CHECKED}"


def test_other_sources_are_counted_or_named():
    passage = {"kind": "passage", "title": "Depth video", "place": "0:41", "text": "Hip at 90 degrees."}
    log = {"kind": "tool", "title": "RPE log", "text": "Squat 100 kg x 5 @ RPE 8"}
    assert line("How deep?", "Below the knee.", [passage, passage]).startswith(
        "Sources: 2 passages · no numbers in the answer"
    )
    assert line("How hard was it?", "RPE 8", [log]).startswith("Sources: RPE log · numbers found in the source")


@pytest.mark.parametrize("answer", ["97.5 kg", "112.5 kg", "Go for it."])
@pytest.mark.parametrize("sources", [SHEET, []])
def test_the_line_never_suggests_that_the_answer_is_right(answer, sources):
    text = line("What did I squat in week 3?", answer, sources)
    assert text.endswith(NOT_CHECKED)
    assert not any(word in text.lower() for word in ("correct", "right", "passed", "verified", "✓", "ok"))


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


def test_a_greeting_and_a_new_entry_have_no_line():
    assert line("Szia, jó reggelt!", "Szia!", []) == ""
    assert line("Log squat 100 kg x 5 at RPE 8", "Please confirm.", [], proposed=True) == ""


def test_questions_with_and_without_a_question_mark():
    for text in ("How deep should I squat", "Milyen mélyre guggoljak", "And the bench?"):
        assert is_question(text), text
    for text in ("Thanks, that helps", "Köszi, holnap jövök", "Log squat 100 kg x 5 at RPE 8"):
        assert not is_question(text), text


def test_numbers_around_a_multiplication_sign():
    assert numbers("3x25kg + 1 x 1.25 kg") == ["3", "25", "1", "1.25"]


def test_requests_to_write_in_english_and_hungarian():
    for text in ("Log squat 100 kg x 5 at RPE 8", "I did 200 kg, RPE 7. Save it.", "Please change week 4 to 125",
                 "Mentsd el: guggolás 170 kg", "A felhúzás 200 kg lett, írd be"):
        assert is_write_request(text), text
    for text in ("Show my RPE log", "What is my best set?", "Mutasd az RPE naplómat", "Mit írt az edző?", "Thanks!"):
        assert not is_write_request(text), text


def test_the_language_of_a_question():
    for text in ("Mennyi a becsült maximumom?", "mekkora suly kell 5 ismetlesre", "És RPE 8-nál?"):
        assert is_hungarian(text), text
    for text in ("Estimate my max from 100 kg x 5", "What weight for a triple at RPE 8?", "And at RPE 8?"):
        assert not is_hungarian(text), text
