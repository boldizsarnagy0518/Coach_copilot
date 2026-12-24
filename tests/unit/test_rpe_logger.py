"""Unit tests for RPE logger tool."""

from unittest.mock import patch

import duckdb
import pytest


@pytest.fixture
def mock_db_connection():
    conn = duckdb.connect(":memory:")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS rpe_logs (
            timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            exercise VARCHAR NOT NULL,
            weight DOUBLE NOT NULL,
            reps INTEGER NOT NULL,
            rpe DOUBLE NOT NULL,
            notes VARCHAR DEFAULT ''
        )
        """
    )
    return conn


@patch("src.tools.rpe_logger._get_db_connection")
def test_log_rpe_success(mock_get_conn, mock_db_connection):
    mock_get_conn.return_value = mock_db_connection

    from src.tools.rpe_logger import log_rpe

    result = log_rpe.invoke(
        {
            "exercise": "squat",
            "weight": 140.0,
            "reps": 5,
            "rpe": 8.0,
            "notes": "felt good",
        }
    )

    assert "Logged" in result
    assert "squat" in result.lower()


@patch("src.tools.rpe_logger._get_db_connection")
def test_log_rpe_validation_error(mock_get_conn, mock_db_connection):
    mock_get_conn.return_value = mock_db_connection

    from src.tools.rpe_logger import log_rpe

    # Pydantic schema validation happens before tool function execution.
    with pytest.raises(Exception):
        log_rpe.invoke({"exercise": "bench", "weight": 100.0, "reps": 3, "rpe": 11.0})


@patch("src.tools.rpe_logger._get_db_connection")
def test_get_history_empty(mock_get_conn, mock_db_connection):
    mock_get_conn.return_value = mock_db_connection

    from src.tools.rpe_logger import get_rpe_history

    result = get_rpe_history.invoke({"days": 7})
    assert "No RPE logs found" in result


@patch("src.tools.rpe_logger._get_db_connection")
def test_get_history_with_data(mock_get_conn, mock_db_connection):
    mock_get_conn.return_value = mock_db_connection

    mock_db_connection.execute(
        "INSERT INTO rpe_logs (exercise, weight, reps, rpe) VALUES (?, ?, ?, ?)",
        ["squat", 140.0, 5, 8.0],
    )

    from src.tools.rpe_logger import get_rpe_history

    result = get_rpe_history.invoke({"days": 7})
    assert "RPE" in result
    assert "squat" in result.lower()
