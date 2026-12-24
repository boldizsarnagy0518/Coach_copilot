"""The agent graph: routing, conversation history, and the configured model."""

import json
import threading
from http.server import BaseHTTPRequestHandler
from socketserver import ThreadingTCPServer

import pytest
from langchain_core.messages import HumanMessage, ToolMessage

from src.agent import nodes
from src.agent.runner import chat
from src.agent.state import AgentState
from src.config import settings
from src.tools import available_tools
from tests.conftest import ANNA
from tests.fakes import ScriptedLLM, tool_call


@pytest.fixture
def ollama_requests(monkeypatch):
    """A stand-in Ollama server that only counts who calls it."""
    seen = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            seen.append(body.get("model"))
            self.send_error(400)  # clients do not retry a 400

        def log_message(self, *_):
            pass

    server = ThreadingTCPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr(settings, "ollama_base_url", f"http://127.0.0.1:{server.server_address[1]}")
    yield seen
    server.shutdown()


# --- bug 3: "hi" inside another word


@pytest.mark.parametrize("text", ["Show my RPE history", "Which squat shoes?", "Heti terv?", "this week?"])
def test_words_that_contain_hi_are_not_small_talk(text, ollama_requests):
    assert nodes.classify_input(AgentState(input=text))["input_type"] != "small_talk"


@pytest.mark.parametrize("text", ["hi", "Hello there!", "Thanks :)", "Szia!", "Köszönöm", "jó reggelt"])
def test_greetings_need_no_model(text, ollama_requests):
    assert nodes.classify_input(AgentState(input=text))["input_type"] == "small_talk"
    assert ollama_requests == []


# --- bug 4: history lost after a tool call, answer generated twice


async def test_history_and_tool_request_survive_a_tool_call(two_athletes, monkeypatch, ollama_requests):
    llm = ScriptedLLM(tool_call("read_training_sheet"), "You squatted 101 kg.", "A second answer.")
    monkeypatch.setattr(nodes, "get_llm", lambda: llm)
    reply = await chat(
        "Show my training sheet",
        athlete=ANNA,
        chat_history=[("human", "My knee hurts."), ("ai", "Noted.")],
    )
    assert reply.answer == "You squatted 101 kg."
    assert reply.tools == ["read_training_sheet"]
    assert len(llm.calls) == 2, "one call asks for the tool, one writes the answer"

    after_tool = llm.calls[-1]
    assert any(isinstance(m, HumanMessage) and "knee hurts" in m.content for m in after_tool)
    kinds = [type(m) for m in after_tool]
    assert kinds.index(ToolMessage) == [bool(getattr(m, "tool_calls", None)) for m in after_tool].index(True) + 1
    assert "101" in next(m.content for m in after_tool if isinstance(m, ToolMessage))


async def test_tool_loop_stops_and_still_answers(two_athletes, monkeypatch, ollama_requests):
    llm = ScriptedLLM(*[tool_call("list_training_sheets", id=str(i)) for i in range(3)], "Done.")
    monkeypatch.setattr(nodes, "get_llm", lambda: llm)
    assert (await chat("Show my training sheet", athlete=ANNA)).answer == "Done."


# --- bug 5: the clarified question was never used


def test_reformulated_question_is_used(monkeypatch):
    llm = ScriptedLLM({"reformulated": "bench press", "was_changed": True})
    monkeypatch.setattr("src.llm.get_fast_llm", lambda: llm)
    assert nodes.reformulate_query(AgentState(input="that thing"))["reformulated_input"] == "bench press"


# --- bug 6: Gemini is configured, but some steps call Ollama


GEMINI_STEPS = [
    (nodes.classify_input, {"input_type": "question"}, {"input_type": "question"}),
    (nodes.grade_documents, {"score": "no"}, {"web_search_needed": True}),
    (
        nodes.reformulate_query,
        {"reformulated": "bench", "was_changed": True},
        {"reformulated_input": "bench"},
    ),
]


@pytest.mark.parametrize("step,reply,result", GEMINI_STEPS, ids=lambda v: getattr(v, "__name__", ""))
def test_every_step_uses_gemini_when_configured(step, reply, result, monkeypatch, ollama_requests):
    monkeypatch.setattr(settings, "llm_provider", "gemini")
    monkeypatch.setattr(settings, "gemini_api_key", "not-a-real-key")
    monkeypatch.setattr("src.llm.ChatGoogleGenerativeAI", lambda **_: ScriptedLLM(reply))
    assert step(AgentState(input="Compare it with that one", context="Some text")) == result
    assert ollama_requests == []


def test_a_failed_classification_goes_to_the_agent(ollama_requests):
    assert nodes.classify_input(AgentState(input="Which one?"))["input_type"] == "command"


def test_channel_tools_are_offered_only_with_a_key(monkeypatch):
    names = {t.name for t in available_tools()}
    assert "read_training_sheet" in names and "search_channel_videos" not in names
    monkeypatch.setattr(settings, "youtube_api_key", "x")
    monkeypatch.setattr(settings, "youtube_channel_id", "x")
    assert "search_channel_videos" in {t.name for t in available_tools()}
