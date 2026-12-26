"""Meet results, stored in a real temporary database."""

import pytest

from src.tools.meet_tracker import get_meet_results, record_meet_result, save_meet_result
from tests.conftest import ANNA, as_athlete
from tests.fakes import propose

pytestmark = pytest.mark.usefixtures("two_athletes")
ME = as_athlete(ANNA)


def ask_to_record(name, day, squat, bench, deadlift, **extra):
    args = {"meet_name": name, "meet_date": day, "squat": squat, "bench": bench, "deadlift": deadlift, **extra}
    return propose(record_meet_result, args, ME)


def record(*args, **extra):
    return save_meet_result(ANNA, ask_to_record(*args, **extra).artifact["update"])


def test_empty():
    assert "No competition results" in get_meet_results.invoke({}, config=ME)


def test_the_tool_only_proposes_a_result():
    message = ask_to_record("Spring Open", "2025-06-15", 200, 140, 240, weight_class="83kg", placing=1)
    assert "total 580 kg" in message.content and "NOT saved" in message.content
    assert message.artifact["update"]["kind"] == "meet"
    assert "No competition results" in get_meet_results.invoke({}, config=ME)


def test_a_confirmed_result_is_saved():
    out = record("Spring Open", "2025-06-15", 200, 140, 240, weight_class="83kg", placing=1)
    assert out.startswith("Saved: Spring Open, 2025-06-15")
    assert "place 1" in get_meet_results.invoke({}, config=ME)


def test_a_wrong_date_or_no_athlete_saves_nothing():
    message = ask_to_record("Spring Open", "last June", 200, 140, 240)
    assert message.content.startswith("Error") and not message.artifact
    update = ask_to_record("Spring Open", "2025-06-15", 200, 140, 240).artifact["update"]
    assert "no athlete is logged in" in save_meet_result("", update).lower()


def test_a_total_below_the_best_is_not_a_pr():
    record("One", "2024-01-01", 200, 100, 200)
    assert "A new best total: +100 kg" in record("Two", "2025-01-01", 250, 100, 250)
    out = record("Three", "2025-06-01", 225, 100, 225)
    assert "new best" not in out and "50 kg below the best total" in out


def test_results_records_and_change():
    record("Old Meet", "2024-01-01", 200, 140, 240, placing=3)
    record("New Meet", "2025-01-01", 210, 135, 250, weight_class="83kg")
    out = get_meet_results.invoke({}, config=ME)
    assert out.index("New Meet (latest)") < out.index("Old Meet")
    assert "place 3" in out and "weight class 83kg" in out
    assert "squat (guggolás) 210 kg, bench press (fekvenyomás) 140 kg" in out
    assert "deadlift (felhúzás) 250 kg, total (összetett) 595 kg" in out
    assert "to the latest: +15 kg" in out
