"""Unit tests for meet tracker tool."""

from unittest.mock import patch

import duckdb
import pytest


@pytest.fixture
def mock_db_connection():
    conn = duckdb.connect(":memory:")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS meet_results (
            meet_date DATE NOT NULL,
            meet_name VARCHAR NOT NULL,
            weight_class VARCHAR,
            squat DOUBLE,
            bench DOUBLE,
            deadlift DOUBLE,
            total DOUBLE,
            place INTEGER,
            notes VARCHAR DEFAULT ''
        )
        """
    )
    return conn


@patch("src.tools.meet_tracker._get_db_connection")
def test_record_meet_success(mock_get_conn, mock_db_connection):
    mock_get_conn.return_value = mock_db_connection

    from src.tools.meet_tracker import record_meet_result

    result = record_meet_result.invoke(
        {
            "meet_name": "National Championships 2025",
            "meet_date": "2025-06-15",
            "squat": 200.0,
            "bench": 140.0,
            "deadlift": 240.0,
            "weight_class": "83kg",
            "placing": 1,
        }
    )

    assert "Recorded" in result
    assert "580" in result


@patch("src.tools.meet_tracker._get_db_connection")
def test_get_pr_history_empty(mock_get_conn, mock_db_connection):
    mock_get_conn.return_value = mock_db_connection

    from src.tools.meet_tracker import get_pr_history

    result = get_pr_history.invoke({})
    assert "No competition results" in result


@patch("src.tools.meet_tracker._get_db_connection")
def test_get_pr_history_with_data(mock_get_conn, mock_db_connection):
    mock_get_conn.return_value = mock_db_connection

    mock_db_connection.execute(
        """
        INSERT INTO meet_results (meet_date, meet_name, squat, bench, deadlift, total)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        ["2025-01-15", "Test Meet", 200.0, 140.0, 240.0, 580.0],
    )

    from src.tools.meet_tracker import get_pr_history

    result = get_pr_history.invoke({})
    assert "Test Meet" in result


@patch("src.tools.meet_tracker._get_db_connection")
def test_compare_to_competition_latest(mock_get_conn, mock_db_connection):
    mock_get_conn.return_value = mock_db_connection

    mock_db_connection.execute(
        """
        INSERT INTO meet_results (meet_date, meet_name, squat, bench, deadlift, total, weight_class)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        ["2025-06-01", "Recent Meet", 200.0, 140.0, 240.0, 580.0, "83kg"],
    )

    from src.tools.meet_tracker import compare_to_competition

    result = compare_to_competition.invoke({})
    assert "Recent Meet" in result
    assert "580" in result
