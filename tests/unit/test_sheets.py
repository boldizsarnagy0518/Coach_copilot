"""Tests for sheets helper functions with lightweight mocks."""

from unittest.mock import MagicMock

from src.tools import sheets


def test_get_client_returns_none_when_credentials_missing(tmp_path):
    missing = tmp_path / "missing.json"
    assert sheets._get_client(str(missing)) is None


def test_get_newest_sheet_prefers_highest_cycle_block():
    ws1 = MagicMock()
    ws1.title = "C2B3"
    ws2 = MagicMock()
    ws2.title = "C3B1"
    ws3 = MagicMock()
    ws3.title = "Random"

    sheet = MagicMock()
    sheet.worksheets.return_value = [ws1, ws2, ws3]

    assert sheets.get_newest_sheet(sheet) == "C3B1"


def test_read_sheet_returns_non_empty_rows_with_real_indexes():
    worksheet = MagicMock()
    worksheet.get_all_values.return_value = [
        ["", ""],
        ["Squat", "140"],
        ["", ""],
        ["Bench", "100"],
    ]

    spreadsheet = MagicMock()
    spreadsheet.worksheet.return_value = worksheet

    rows = sheets.read_sheet(spreadsheet, "C1B1")

    assert rows == [(2, ["Squat", "140"]), (4, ["Bench", "100"])]
