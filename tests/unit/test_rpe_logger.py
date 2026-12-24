"""RPE log, stored in a real temporary database."""

import duckdb
import pytest

from src.config import settings
from src.tools.rpe_logger import get_rpe_history, log_rpe
from tests.conftest import ANNA, as_athlete

pytestmark = pytest.mark.usefixtures("two_athletes")
ME = as_athlete(ANNA)


def test_log_and_read_back():
    out = log_rpe.invoke(
        {"exercise": "Squat", "weight": 140, "reps": 5, "rpe": 8, "notes": "felt good"}, config=ME
    )
    assert "140.0kg x 5 @ RPE 8.0" in out
    history = get_rpe_history.invoke({"exercise": "squat", "days": 7}, config=ME)
    assert "Squat 140.0kg x 5 @ RPE 8.0 (felt good)" in history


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
