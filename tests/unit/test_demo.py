"""Demo mode: fictional, separate athletes and no credentials."""

import pytest

from src import demo
from src.config import settings
from src.tools import sheets
from src.tools.meet_tracker import get_meet_results
from src.tools.rpe_logger import get_rpe_history
from src.training_sheet import parse
from tests.conftest import as_athlete


@pytest.fixture
def demo_mode(monkeypatch, tmp_path):
    for name in ("demo", "athlete_pins", "duckdb_path", "chroma_persist_directory", "knowledge_directory"):
        monkeypatch.setattr(settings, name, getattr(settings, name))
    monkeypatch.setattr(sheets, "_get_client", sheets._get_client)
    demo.prepare(tmp_path / "demo")


def test_every_demo_row_is_understood():
    for spreadsheet in demo.spreadsheets():
        for tab in spreadsheet.worksheets():
            entries = parse(tab.get_all_values())
            assert entries and all(e.week and e.day and e.values["weight"] for e in entries)


def test_both_athletes_have_their_own_data(demo_mode):
    def everything(name):
        config = as_athlete(name)
        return "\n".join(
            tool.invoke(args, config=config)
            for tool, args in (
                (sheets.read_training_sheet, {}),
                (get_rpe_history, {"days": 7}),
                (get_meet_results, {}),
            )
        )

    vera, max_ = everything(demo.VERA), everything(demo.MAX)
    assert "planned 102.5 kg" in vera and "City Cup" in vera and "soft brace" in vera
    assert "actual 190 kg" in max_ and "River Classic" in max_ and "knee felt stiff" in max_
    assert "River Classic" not in vera and "City Cup" not in max_ and "190" not in vera


def test_demo_does_not_touch_the_real_log(demo_mode, tmp_path):
    assert settings.duckdb_path == tmp_path / "demo" / "log.duckdb"
    assert set(__import__("json").loads(settings.athlete_pins)) == {demo.VERA, demo.MAX}
