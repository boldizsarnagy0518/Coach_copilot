"""Meet results, stored in a real temporary database."""

import pytest

from src.tools.meet_tracker import (
    compare_to_competition,
    get_pr_history,
    record_meet_result,
)
from tests.conftest import ANNA, as_athlete

pytestmark = pytest.mark.usefixtures("two_athletes")
ME = as_athlete(ANNA)


def record(name, day, squat, bench, deadlift, **extra):
    return record_meet_result.invoke(
        {"meet_name": name, "meet_date": day, "squat": squat, "bench": bench, "deadlift": deadlift, **extra},
        config=ME,
    )


def test_empty():
    assert "No competition results" in get_pr_history.invoke({}, config=ME)
    assert "No competition results" in compare_to_competition.invoke({}, config=ME)


def test_record_shows_total_and_place():
    out = record("Spring Open", "2025-06-15", 200, 140, 240, weight_class="83kg", placing=1)
    assert "580.0kg @ 83kg | Placing: 1" in out


def test_a_total_below_the_best_is_not_a_pr():
    record("One", "2024-01-01", 200, 100, 200)
    assert "PR! +100.0kg" in record("Two", "2025-01-01", 250, 100, 250)
    out = record("Three", "2025-06-01", 225, 100, 225)
    assert "PR!" not in out and "50.0kg below previous best" in out


def test_history_and_latest_meet():
    record("Old Meet", "2024-01-01", 200, 140, 240)
    record("New Meet", "2025-01-01", 210, 135, 250)
    history = get_pr_history.invoke({}, config=ME)
    assert "Squat: 210.0kg | Bench: 140.0kg | Deadlift: 250.0kg" in history
    assert "New Meet" in compare_to_competition.invoke({}, config=ME)
    assert "Old Meet" in compare_to_competition.invoke({"meet_name": "old"}, config=ME)


def test_history_can_be_limited_to_one_lift():
    record("Old Meet", "2024-01-01", 200, 140, 240)
    record("New Meet", "2025-01-01", 210, 135, 250)
    bench = get_pr_history.invoke({"lift": "bench"}, config=ME)
    assert "Bench 140.0kg" in bench and "Squat" not in bench and "New Meet" not in bench
