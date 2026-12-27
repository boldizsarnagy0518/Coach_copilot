"""Without the word RPE from the user, the model gets the same input as before the RPE chart.

main_model_input.jsonl has the two requests that commit 3631854 (main without the chart) sent to
Ollama: one with the question, one with a calculator result. After a wanted change of the prompt
or the tools, write it again: uv run python -m tests.unit.test_model_input
"""

import asyncio
import json
import re
import threading
from datetime import date
from functools import cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

import pytest

from src.agent.runner import chat
from src.config import settings
from tests.conftest import ANNA

REFERENCE = Path(__file__).with_name("main_model_input.jsonl")
LINES = Path("evals/questions.jsonl").read_text(encoding="utf-8").splitlines()
QUESTIONS = [q for q in (json.loads(line)["q"] for line in LINES) if "rpe" not in q.lower()]


class Ollama(BaseHTTPRequestHandler):
    """Asks for the calculator first, then answers. Keeps every request."""

    requests = []

    def do_POST(self):
        self.requests.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
        call = {"function": {"name": "calculate_e1rm", "arguments": {"weight": 190, "reps": 3}}}
        message = {"role": "assistant", "content": "", "tool_calls": [call]}
        if len(self.requests) > 1:
            message = {"role": "assistant", "content": "Done."}
        body = json.dumps({"model": "x", "message": message, "done": True, "done_reason": "stop"})
        self.send_response(200)
        self.end_headers()
        self.wfile.write(body.encode())

    def log_message(self, *_):
        pass


@cache
def server_url() -> str:
    """One server for all questions, because a new client costs about two seconds."""
    server = ThreadingHTTPServer(("127.0.0.1", 0), Ollama)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{server.server_port}"


async def sent(question: str, history=None) -> list[dict]:
    """Both requests to the model. Only the question, the date and random ids are replaced."""
    Ollama.requests.clear()
    with patch.object(settings, "ollama_base_url", server_url()):
        await chat(question, athlete=ANNA, chat_history=history)
    for message in (m for request in Ollama.requests for m in request["messages"]):
        if message["role"] == "user" and message["content"] == question:
            message["content"] = "QUESTION"
    text = json.dumps(Ollama.requests, ensure_ascii=False).replace(f"{date.today():%A, %Y-%m-%d}", "DATE")
    return json.loads(re.sub(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}", "ID", text))


def reference() -> list[dict]:
    return [json.loads(line) for line in REFERENCE.read_text(encoding="utf-8").splitlines()]


def test_there_are_28_questions_without_rpe():
    assert len(LINES) == 32 and len(QUESTIONS) == 28


@pytest.mark.parametrize("question", QUESTIONS)
async def test_same_input_as_on_main(question):
    assert await sent(question) == reference()


@pytest.mark.parametrize("question, history, offered", [
    ("How heavy for 5 reps at RPE 8?", None, True),
    ("And for 5 reps?", [("human", "How heavy for 3 reps at rpe 8?"), ("ai", "170 kg.")], True),
    ("And for 5 reps?", [("human", "How hard was it?"), ("ai", "It was RPE 8.")], False),
])
async def test_the_chart_is_offered_only_if_the_user_wrote_rpe(question, history, offered):
    request, main = (await sent(question, history))[0], reference()[0]
    assert (request["messages"][0] != main["messages"][0]) == offered
    assert (request["tools"] != main["tools"]) == offered
    assert ("calculate_training_weight" in str(request)) == offered


if __name__ == "__main__":
    requests = asyncio.run(sent(QUESTIONS[0]))
    REFERENCE.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in requests), encoding="utf-8")
