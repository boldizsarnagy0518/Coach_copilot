"""Opening spreadsheets and finding the newest block."""

from src.tools import sheets
from tests.fakes import FakeClient, FakeSpreadsheet


def test_no_credentials_means_no_client(tmp_path):
    assert sheets._get_client(str(tmp_path / "missing.json")) is None


def test_newest_block_has_the_highest_cycle_then_block():
    sheet = FakeSpreadsheet("A", {"C2B3": [], "C3B1": [], "Notes": [], "C2B10": []})
    assert sheets.get_newest_sheet(sheet) == "C3B1"


def test_two_spreadsheets_with_one_title_open_neither(monkeypatch):
    twins = FakeClient([FakeSpreadsheet("Same", {"C1B1": []}), FakeSpreadsheet("Same", {"C1B1": []})])
    monkeypatch.setattr(sheets, "_get_client", lambda *a: twins)
    assert sheets.open_athlete_sheet("Same") is None
