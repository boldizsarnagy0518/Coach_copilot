"""The model can only propose a sheet change. Writing needs the user."""

import pytest

from src.tools.sheets import apply_cell_update, update_training_cell
from tests.conftest import ANNA, BELA, as_athlete

SQUAT = {"exercise": "squat", "week": "1", "field": "planned_weight", "value": "105"}


def propose(athlete, **changes):
    call = {
        "name": "update_training_cell",
        "args": {**SQUAT, **changes},
        "id": "1",
        "type": "tool_call",
    }
    return update_training_cell.invoke(call, config=as_athlete(athlete))


def test_tool_shows_old_and_new_value_but_does_not_write(two_athletes):
    message = propose(ANNA)
    assert two_athletes[ANNA].sheet1.writes == []
    assert "101 -> 105" in message.content and "NOT written" in message.content
    assert message.artifact["update"] == {
        "sheet": "C1B1",
        "cell": "E3",
        "label": "Week 1, Monday, Squat, planned weight",
        "old": "101",
        "new": "105",
    }


def test_confirmed_change_is_written_once_to_the_right_athlete(two_athletes):
    update = propose(ANNA).artifact["update"]
    assert apply_cell_update(ANNA, update).startswith("Saved")
    assert two_athletes[ANNA].sheet1.writes == [("E3", "105")]
    assert two_athletes[BELA].sheet1.writes == []


def test_change_is_not_written_when_the_cell_changed_meanwhile(two_athletes):
    update = propose(ANNA).artifact["update"]
    two_athletes[ANNA].sheet1.rows[2][4] = "103"
    assert "103" in apply_cell_update(ANNA, update)
    assert two_athletes[ANNA].sheet1.writes == []


def test_an_empty_cell_can_be_filled(two_athletes):
    update = propose(ANNA, field="actual_weight", value="102.5 kg").artifact["update"]
    assert (update["cell"], update["old"], update["new"]) == ("G3", "", "102.5")
    apply_cell_update(ANNA, update)
    assert two_athletes[ANNA].sheet1.writes == [("G3", "102.5")]


@pytest.mark.parametrize(
    "changes",
    [
        {"exercise": "leg press"},
        {"week": "9"},
        {"exercise": ""},  # two rows in this week
        {"field": "note"},  # this sheet has no such column
        {"value": '=IMPORTXML("http://example.com","//a")'},
    ],
)
def test_unclear_or_unsafe_changes_are_refused(two_athletes, changes):
    message = propose(ANNA, **changes)
    assert message.content.startswith("Error") and not message.artifact
