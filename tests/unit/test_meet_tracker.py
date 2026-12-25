"""Meet results, stored in a real temporary database."""

import pytest

from src.tools.meet_tracker import get_meet_results, record_meet_result
from tests.conftest import ANNA, as_athlete

pytestmark = pytest.mark.usefixtures("two_athletes")
ME = as_athlete(ANNA)


def record(name, day, squat, bench, deadlift, **extra):
    return record_meet_result.invoke(
        {"meet_name": name, "meet_date": day, "squat": squat, "bench": bench, "deadlift": deadlift, **extra},
        config=ME,
    )


def test_empty():
    assert "No competition results" in get_meet_results.invoke({}, config=ME)


def test_record_shows_total_and_place():
    out = record("Spring Open", "2025-06-15", 200, 140, 240, weight_class="83kg", placing=1)
    assert "580.0kg @ 83kg | Placing: 1" in out


def test_a_total_below_the_best_is_not_a_pr():
    record("One", "2024-01-01", 200, 100, 200)
    assert "PR! +100.0kg" in record("Two", "2025-01-01", 250, 100, 250)
    out = record("Three", "2025-06-01", 225, 100, 225)
    assert "PR!" not in out and "50.0kg below previous best" in out


def test_results_records_and_change():
    record("Old Meet", "2024-01-01", 200, 140, 240, placing=3)
    record("New Meet", "2025-01-01", 210, 135, 250, weight_class="83kg")
    out = get_meet_results.invoke({}, config=ME)
    assert out.index("New Meet (latest)") < out.index("Old Meet")
    assert "place 3" in out and "weight class 83kg" in out
    assert "squat (guggolás) 210 kg, bench press (fekvenyomás) 140 kg" in out
    assert "deadlift (felhúzás) 250 kg, total (összetett) 595 kg" in out
    assert "to the latest: +15 kg" in out
