"""RPE log, stored in a real temporary database."""

import duckdb
import pytest

from src.config import settings
from src.tools.rpe_logger import get_rpe_history, log_rpe, save_set
from tests.conftest import ANNA, as_athlete
from tests.fakes import propose

pytestmark = pytest.mark.usefixtures("two_athletes")
ME = as_athlete(ANNA)


SET = {"exercise": "Squat", "weight": 140, "reps": 5, "rpe": 8, "notes": "felt good"}


def test_the_tool_only_proposes_a_set():
    message = propose(log_rpe, SET, ME)
    assert "Squat 140 kg x 5 @ RPE 8" in message.content and "NOT saved" in message.content
    assert message.artifact["update"] == {"kind": "rpe", **SET, "exercise": "squat"}
    assert "No RPE logs found" in get_rpe_history.invoke({"days": 7}, config=ME)


def test_a_confirmed_set_is_saved_and_read_back():
    out = save_set(ANNA, propose(log_rpe, SET, ME).artifact["update"])
    assert out.startswith("Saved: Squat 140 kg x 5 @ RPE 8") and "8 (1 set)" in out
    history = get_rpe_history.invoke({"exercise": "squat", "days": 7}, config=ME)
    assert "Squat 140 kg x 5 @ RPE 8 (felt good)" in history


def test_nothing_is_saved_without_an_athlete():
    update = propose(log_rpe, SET, ME).artifact["update"]
    assert "no athlete is logged in" in save_set("", update).lower()


def test_rpe_above_ten_is_rejected():
    with pytest.raises(Exception, match="less than or equal to 10"):
        log_rpe.invoke({"exercise": "bench", "weight": 100, "reps": 3, "rpe": 11}, config=ME)


def test_empty_history():
    assert "No RPE logs found" in get_rpe_history.invoke({"days": 7}, config=ME)


def test_old_database_without_athletes_is_upgraded_and_stays_hidden():
    with duckdb.connect(str(settings.duckdb_path)) as conn:
        conn.execute(
            "CREATE TABLE rpe_logs (timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP, exercise VARCHAR,"
            " weight DOUBLE, reps INTEGER, rpe DOUBLE, notes VARCHAR)"
        )
        conn.execute("INSERT INTO rpe_logs (exercise, weight, reps, rpe) VALUES ('squat', 99, 1, 9)")
    assert "No RPE logs found" in get_rpe_history.invoke({"days": 7}, config=ME)
    with duckdb.connect(str(settings.duckdb_path)) as conn:
        assert conn.execute("SELECT COUNT(*) FROM rpe_logs").fetchone()[0] == 1
