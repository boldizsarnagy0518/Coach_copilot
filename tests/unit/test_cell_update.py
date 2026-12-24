"""The model can only propose a sheet change. Writing needs the user."""

import pytest

from src.tools.sheets import apply_cell_update, update_training_cell
from tests.conftest import ANNA, BELA, as_athlete


def propose(athlete, cell="B1", value="105"):
    call = {
        "name": "update_training_cell",
        "args": {"cell": cell, "value": value},
        "id": "1",
        "type": "tool_call",
    }
    return update_training_cell.invoke(call, config=as_athlete(athlete))


def test_tool_shows_old_and_new_value_but_does_not_write(two_athletes):
    message = propose(ANNA)
    assert two_athletes[ANNA].sheet1.writes == []
    assert "101" in message.content and "105" in message.content
    assert "not written" in message.content.lower()
    update = message.artifact["update"]
    assert (update["sheet"], update["cell"], update["old"], update["new"]) == ("C1B1", "B1", "101", "105")


def test_confirmed_change_is_written_once_to_the_right_athlete(two_athletes):
    update = propose(ANNA).artifact["update"]
    assert apply_cell_update(ANNA, update).startswith("Saved")
    assert two_athletes[ANNA].sheet1.writes == [("B1", "105")]
    assert two_athletes[BELA].sheet1.writes == []


def test_change_is_not_written_when_the_cell_changed_meanwhile(two_athletes):
    update = propose(ANNA).artifact["update"]
    two_athletes[ANNA].sheet1.rows[0][1] = "103"
    assert "103" in apply_cell_update(ANNA, update)
    assert two_athletes[ANNA].sheet1.writes == []


@pytest.mark.parametrize("cell", ["Squat", "A1:B2", "", "A0"])
def test_only_a_single_cell_is_accepted(two_athletes, cell):
    message = propose(ANNA, cell=cell)
    assert "Error" in message.content and not message.artifact


def test_formula_is_rejected(two_athletes):
    message = propose(ANNA, value='=IMPORTXML("http://example.com","//a")')
    assert "Error" in message.content and not message.artifact
