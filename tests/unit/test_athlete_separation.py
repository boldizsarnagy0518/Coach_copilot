"""Every tool works with the logged-in athlete's data only."""

from types import SimpleNamespace

import pytest

import src.app as ui_app
from src.agent.runner import chat

from src.tools import ALL_TOOLS
from src.tools.knowledge import search_knowledge
from src.tools.meet_tracker import get_meet_results, record_meet_result, save_meet_result
from src.tools.rpe_logger import get_rpe_history, log_rpe, save_set
from src.tools.sheets import list_training_sheets, read_training_sheet, update_training_cell
from tests.conftest import ANNA, BELA, as_athlete
from tests.fakes import propose

DATA_TOOLS = [
    (read_training_sheet, {}),
    (list_training_sheets, {}),
    (search_knowledge, {"query": "brace"}),
    (update_training_cell, {"exercise": "squat", "week": "1", "value": "1"}),
    (log_rpe, {"exercise": "squat", "weight": 100, "reps": 5, "rpe": 7}),
    (get_rpe_history, {"days": 7}),
    (
        record_meet_result,
        {"meet_name": "M", "meet_date": "2020-01-01", "squat": 1, "bench": 1, "deadlift": 1},
    ),
    (get_meet_results, {}),
]


def test_each_athlete_reads_their_own_sheet(two_athletes):
    anna = read_training_sheet.invoke({}, config=as_athlete(ANNA))
    bela = read_training_sheet.invoke({}, config=as_athlete(BELA))
    assert "101" in anna and "202" not in anna
    assert "202" in bela and "101" not in bela


def test_model_cannot_choose_the_athlete(two_athletes):
    out = read_training_sheet.invoke(
        {"athlete": BELA, "block": BELA, "config": as_athlete(BELA)},
        config=as_athlete(ANNA),
    )
    assert "202" not in out
    for tool in ALL_TOOLS:
        assert not {"athlete", "config"} & set(tool.args), tool.name


def test_rpe_log_is_separate(two_athletes):
    def save(weight, rpe, athlete):
        args = {"exercise": "squat", "weight": weight, "reps": 5, "rpe": rpe}
        return save_set(athlete, propose(log_rpe, args, as_athlete(athlete)).artifact["update"])

    save(111, 7, ANNA)
    assert "9 (1 set)" in save(222, 9, BELA)  # the average does not include Anna's set
    assert "222" not in get_rpe_history.invoke({"days": 7}, config=as_athlete(ANNA))
    assert "111" not in get_rpe_history.invoke({"exercise": "squat"}, config=as_athlete(BELA))


def test_meet_results_are_separate(two_athletes):
    def save(name, kg, athlete):
        args = {"meet_name": name, "meet_date": "2020-01-01", "squat": kg, "bench": kg, "deadlift": kg}
        return save_meet_result(athlete, propose(record_meet_result, args, as_athlete(athlete)).artifact["update"])

    save("Anna Open", 100, ANNA)
    assert "best total" not in save("Bela Open", 200, BELA)
    assert "Bela Open" not in get_meet_results.invoke({}, config=as_athlete(ANNA))
    assert "Anna Open" not in get_meet_results.invoke({}, config=as_athlete(BELA))


@pytest.mark.parametrize("tool,args", DATA_TOOLS, ids=lambda v: getattr(v, "name", ""))
def test_tools_refuse_without_a_login(two_athletes, tool, args):
    for config in (None, as_athlete(None), {"configurable": {"athlete": "  "}}):
        assert "no athlete is logged in" in tool.invoke(args, config=config).lower()


def test_unknown_athlete_gets_no_sheet(two_athletes):
    out = read_training_sheet.invoke({}, config=as_athlete("Somebody Else"))
    assert "101" not in out and "202" not in out


async def test_chat_refuses_without_a_login():
    with pytest.raises(PermissionError):
        await chat("Show my squat", athlete="")


def test_saved_chats_are_separate_in_one_browser(monkeypatch):
    browser = {"athlete_name": ANNA}
    monkeypatch.setattr(ui_app, "app", SimpleNamespace(storage=SimpleNamespace(user=browser)))
    ui_app.save_chat(ui_app.ChatState(messages=[{"role": "human", "content": "Anna only"}]))
    assert len(ui_app.saved_chats()) == 1
    browser["athlete_name"] = BELA
    assert ui_app.saved_chats() == []


def test_an_unknown_exercise_name_shows_the_whole_week(two_athletes):
    out = read_training_sheet.invoke({"exercise": "evezés", "week": "1"}, config=as_athlete(ANNA))
    assert "No exercise is called 'evezés'" in out and "101" in out and "51" in out
