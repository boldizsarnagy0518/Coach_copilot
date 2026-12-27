"""The agent graph: tool calls, conversation history, and the configured model."""

import json
import threading
from http.server import BaseHTTPRequestHandler
from socketserver import ThreadingTCPServer

import pytest
from langchain_core.documents import Document
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage

from src.agent import graph
from src.agent.runner import HISTORY, chat
from src.config import settings
from src.tools import available_tools
from src.tools.meet_tracker import get_meet_results
from src.tools.rpe_logger import get_rpe_history
from tests.conftest import ANNA, as_athlete
from tests.fakes import ScriptedLLM, tool_call


@pytest.fixture
def model(monkeypatch):
    """Use prepared replies instead of a language model."""

    def use(*replies):
        llm = ScriptedLLM(*replies)
        monkeypatch.setattr(graph, "get_llm", lambda: llm)
        return llm

    return use


async def test_history_and_tool_request_survive_a_tool_call(two_athletes, model):
    llm = model(tool_call("read_training_sheet"), "You squatted 101 kg.", "A second answer.")
    reply = await chat(
        "Show my training sheet",
        athlete=ANNA,
        chat_history=[("human", "My knee hurts."), ("ai", "Noted.")],
    )
    assert reply.answer == "You squatted 101 kg."
    assert len(llm.calls) == 2, "one call asks for the tool, one writes the answer"

    system, first, _, question, request, result = llm.calls[-1]
    assert isinstance(system, SystemMessage) and "knee hurts" in first.content
    assert question.content == "Show my training sheet"
    assert request.tool_calls and isinstance(result, ToolMessage) and "101" in result.content


async def test_reply_says_what_it_is_based_on(two_athletes, model):
    model(tool_call("read_training_sheet"), "Done.")
    reply = await chat("Show my training sheet", athlete=ANNA)
    assert reply.tools == ["read_training_sheet"]
    assert [line["ref"] for line in reply.sources[0]["lines"]] == ["B3", "B4"]


async def test_a_proposed_change_is_not_written(two_athletes, model):
    model(tool_call(
            "update_training_cell",
            {"exercise": "squat", "week": "1", "field": "planned_weight", "value": "105"},
        ), "Please confirm.")
    reply = await chat("Set my squat to 105", athlete=ANNA)
    assert reply.updates[0]["new"] == "105"
    assert two_athletes[ANNA].sheet1.writes == []


async def test_a_forgotten_week_is_taken_from_the_question(two_athletes, model):
    args = {"exercise": "guggolás", "value": "102,5", "block": "edzésterv"}
    model(tool_call("update_training_cell", args), "Please confirm.")
    reply = await chat("Írd be: az 1. heti guggolás 102,5 kg volt", athlete=ANNA)
    assert reply.updates[0]["cell"] == "G3"

    model(tool_call("update_training_cell", {**args, "exercise": "bench"}), "Done, saved!")
    reply = await chat("Írd be: a 9. heti fekvenyomás 60 kg volt", athlete=ANNA)
    assert not reply.updates and reply.not_written


async def test_a_set_and_a_meet_wait_for_the_user(two_athletes, model):
    squat = {"exercise": "squat", "weight": 100, "reps": 5, "rpe": 8}
    model(tool_call("log_rpe", squat), tool_call("log_rpe", squat), "Saved!")
    reply = await chat("Log squat 100 kg x 5 at RPE 8", athlete=ANNA)
    assert [u["kind"] for u in reply.updates] == ["rpe"], "the same set twice is one card"
    assert reply.sources == [] and not reply.not_written

    meet = {"meet_name": "Open", "meet_date": "2025-06-15", "squat": 200, "bench": 140, "deadlift": 240}
    model(tool_call("record_meet_result", meet), "Saved!")
    assert (await chat("Save my meet", athlete=ANNA)).updates[0]["kind"] == "meet"
    for tool, empty in ((get_rpe_history, "No RPE logs"), (get_meet_results, "No competition results")):
        assert empty in tool.invoke({}, config=as_athlete(ANNA))


async def test_a_set_without_an_rpe_is_not_a_proposal(two_athletes, model):
    model(tool_call("log_rpe", {"exercise": "squat", "weight": 100}), "Saved!")
    reply = await chat("Log squat 100 kg", athlete=ANNA)
    assert not reply.updates and "Nothing is saved" in reply.not_written


COPIED = "Your set has been saved. Press the button below."  # the model repeats its last answer
EARLIER = [("human", "Log bench 60 kg x 5 at RPE 7"), ("ai", COPIED)]


async def test_a_copied_answer_does_not_replace_the_card(two_athletes, model):
    squat = {"exercise": "squat", "weight": 100, "reps": 5, "rpe": 8}
    llm = model(COPIED, tool_call("log_rpe", squat), "Please confirm.")
    reply = await chat("Log squat 100 kg x 5 at RPE 8", athlete=ANNA, chat_history=EARLIER)
    assert reply.updates[0]["exercise"] == "squat" and reply.answer == "Please confirm."
    assert [m.content for m in llm.calls[1][1:]] == ["Log squat 100 kg x 5 at RPE 8"]


async def test_a_request_without_a_card_says_that_nothing_is_written(two_athletes, model):
    model(COPIED, COPIED)
    reply = await chat("Log squat 100 kg x 5 at RPE 8", athlete=ANNA, chat_history=EARLIER)
    assert not reply.updates and "Nothing is written" in reply.not_written

    model(tool_call("read_training_sheet", {"week": "1"}), "It is 105 kg now.")
    reply = await chat("Az 1. heti guggolás 105 kg lett, írd be", athlete=ANNA)
    assert "Nothing is written" in reply.not_written

    model(tool_call("read_training_sheet"), "Here it is.")
    assert not (await chat("Show my training sheet", athlete=ANNA)).not_written


async def test_model_cannot_reach_another_athlete(two_athletes, model):
    model(tool_call("read_training_sheet", {"athlete": "Bela Training", "block": "Bela Training"}), "ok")
    reply = await chat("Show Bela's sheet", athlete=ANNA)
    assert "202" not in str(reply.sources)


@pytest.mark.parametrize("first", ['Search_knowledge("depth")', "Just go lower."])
async def test_a_question_without_a_tool_call_is_searched_in_the_files(
    two_athletes, model, monkeypatch, first
):
    passage = Document("Hip crease below the knee.", metadata={"source": "Depth video"})
    monkeypatch.setattr("src.tools.knowledge.search", lambda query, *_: [(passage, 0.8)])
    llm = model(first, "The hip crease has to be below the knee.")
    reply = await chat("How deep should I squat?", athlete=ANNA)
    assert reply.answer.startswith("The hip crease")
    assert reply.sources[0]["title"] == "Depth video"
    assert "Hip crease below" in llm.calls[-1][-1].content
    assert not any(first in str(m.content) for m in llm.calls[-1])


async def test_an_answer_that_was_cut_says_so(two_athletes, model):
    model(AIMessage("The same again, the same", response_metadata={"done_reason": "length"}))
    assert (await chat("Tell me something", athlete=ANNA)).answer.endswith("(This answer was cut.)")


@pytest.mark.parametrize("text", ["Thanks, I will train tomorrow", "Hey there, how are you?", "Szia, hogy vagy?"])
async def test_small_talk_is_not_searched(two_athletes, model, text):
    llm = model("See you!")
    reply = await chat(text, athlete=ANNA)
    assert reply.answer == "See you!" and not reply.tools and len(llm.calls) == 1


async def test_a_question_about_a_week_without_a_tool_call_reads_the_sheet(two_athletes, model):
    model("You missed nothing.", "You have planned 101 kg.")
    reply = await chat("Did I miss a weight in week 1?", athlete=ANNA)
    assert reply.tools == ["read_training_sheet"]


async def test_tool_loop_stops_and_still_answers(two_athletes, model):
    llm = model(*[tool_call("list_training_sheets", id=str(i)) for i in range(4)], "Done.")
    assert (await chat("Show my training sheet", athlete=ANNA)).answer == "Done."
    assert len(llm.bound) == 4, "the last call has no tools"


async def test_a_broken_tool_does_not_break_the_chat(two_athletes, model, monkeypatch):
    def broken(*_):
        raise ConnectionError("secret-internal-address")

    monkeypatch.setattr("src.tools.sheets.open_athlete_sheet", broken)
    llm = model(tool_call("read_training_sheet"), "It did not work.")
    reply = await chat("Show my training sheet", athlete=ANNA)
    assert reply.answer == "It did not work." and reply.sources == []
    assert "secret-internal-address" not in llm.calls[-1][-1].content


async def test_a_wrong_tool_input_is_explained_to_the_model(two_athletes, model):
    llm = model(tool_call("update_training_cell", {"exercise": "squat"}), "Which weight?")
    await chat("Set my squat", athlete=ANNA)
    assert "value" in llm.calls[-1][-1].content and "required" in llm.calls[-1][-1].content.lower()


WEIGHT = tool_call("calculate_training_weight", {"max_weight": 200, "reps": 5, "rpe": 7.5})


@pytest.mark.parametrize("question, method", [
    ("What weight for 5 reps at RPE 7.5 if my max is 200 kg?", "By the RPE chart"),
    ("Mekkora súly kell 5 ismétlésre RPE 7,5-ön, ha 200 kg a maximumom?", "Az RPE-táblázat szerint"),
])
async def test_the_calculator_gives_the_answer_itself(two_athletes, model, question, method):
    model(WEIGHT, "Use about 160 kg.")
    reply = await chat(question, athlete=ANNA)
    assert reply.answer.startswith(method) and "\n" not in reply.answer
    assert all(part in reply.answer for part in ("79.9%", "159.8 kg", "160 kg"))
    assert reply.sources[0]["title"] == "Calculator" and "79.9%" in reply.sources[0]["text"]


@pytest.mark.parametrize("question, answer", [
    ("What weight for 5 reps at RPE 7.3 if my max is 200 kg?", "The RPE chart has no value"),
    ("Mekkora súly kell 5 ismétlésre RPE 7,3-on, ha 200 kg a maximumom?", "Az RPE-táblázatban nincs érték"),
])
async def test_the_model_cannot_guess_a_value_outside_the_chart(two_athletes, model, question, answer):
    llm = model(tool_call("calculate_training_weight", {"max_weight": 200, "reps": 5, "rpe": 7.3}), "Take 158 kg.")
    reply = await chat(question, athlete=ANNA)
    assert reply.answer.startswith(answer) and "158" not in reply.answer and len(llm.calls) == 1
    assert reply.sources[0]["title"] == "Calculator"


async def test_an_rpe_that_the_user_never_wrote_is_dropped(two_athletes, model):
    model(tool_call("calculate_e1rm", {"weight": 80, "reps": 8, "rpe": 8}), "")
    assert "Epley" in (await chat("What is my max if I did 80 kg for eight?", athlete=ANNA)).answer

    llm = model(tool_call("calculate_training_weight", {"max_weight": 200, "reps": 5, "rpe": 8}))
    reply = await chat("What weight for 5 reps if my max is 200 kg?", athlete=ANNA)
    assert reply.answer.startswith("The RPE is missing") and len(llm.calls) == 1


async def test_an_rpe_from_earlier_in_the_chat_counts(two_athletes, model):
    model(WEIGHT, "")
    earlier = [("human", "What weight for 3 reps at RPE 7.5 if my max is 200 kg?"), ("ai", "170 kg.")]
    assert "159.8 kg" in (await chat("And for 5 reps?", athlete=ANNA, chat_history=earlier)).answer


async def test_a_forgotten_rpe_is_asked_from_the_model_again(two_athletes, model):
    forgotten = tool_call("calculate_e1rm", {"weight": 100, "reps": 5})
    llm = model(forgotten, tool_call("calculate_e1rm", {"weight": 100, "reps": 5, "rpe": 7.5}), "")
    reply = await chat("Estimate my max from 100 kg x 5, RPE 7.5", athlete=ANNA)
    assert "names an RPE" in llm.calls[1][-1].content
    assert "125.2 kg" in reply.answer and "Epley" not in reply.answer


async def test_a_calculator_result_can_go_into_the_next_tool(two_athletes, model):
    model(WEIGHT, tool_call("calculate_plates", {"target": 160}), "Two 25s, one 20 per side.")
    reply = await chat("Which plates for 5 reps at RPE 7.5 if my max is 200 kg?", athlete=ANNA)
    assert reply.answer == "Two 25s, one 20 per side."


async def test_long_chats_are_shortened(two_athletes, model):
    llm = model("ok")
    old = [("human", f"q{i}") if i % 2 == 0 else ("ai", f"a{i}") for i in range(40)]
    await chat("Now", athlete=ANNA, chat_history=old)
    asked = llm.calls[0][1:]
    assert len(asked) == HISTORY + 1 and isinstance(asked[0], HumanMessage)


async def test_ollama_is_not_called_when_gemini_is_configured(two_athletes, monkeypatch):
    seen = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            seen.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            self.send_error(400)

        def log_message(self, *_):
            pass

    server = ThreadingTCPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr(settings, "ollama_base_url", f"http://127.0.0.1:{server.server_address[1]}")
    monkeypatch.setattr(settings, "llm_provider", "gemini")
    monkeypatch.setattr(settings, "gemini_api_key", "not-a-real-key")
    llm = ScriptedLLM(tool_call("list_training_sheets"), "One block.")
    monkeypatch.setattr("src.llm.ChatGoogleGenerativeAI", lambda **_: llm)
    assert (await chat("Which blocks do I have?", athlete=ANNA)).answer == "One block."
    server.shutdown()
    assert seen == []


def test_channel_tools_are_offered_only_with_a_key(monkeypatch):
    names = {t.name for t in available_tools()}
    assert "read_training_sheet" in names and "search_channel_videos" not in names
    monkeypatch.setattr(settings, "youtube_api_key", "x")
    monkeypatch.setattr(settings, "youtube_channel_id", "x")
    monkeypatch.setattr(settings, "youtube_channel_url", "https://www.youtube.com/@example")
    assert "search_channel_videos" in {t.name for t in available_tools()}
