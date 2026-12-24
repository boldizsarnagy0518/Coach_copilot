"""Does each step of the graph help? Compares first decisions with the real local models.

Parts: route (classify with and without reformulate), agent (one agent with a
knowledge tool instead of classify), search (plan and reformulate as search text, grade).
"""

import json
import sys
import time
from pathlib import Path

from langchain_core.messages import HumanMessage, SystemMessage

from src import demo

demo.prepare(Path(".demo"))
from src.agent import nodes  # noqa: E402
from src.agent.state import AgentState  # noqa: E402
from src.llm import get_llm  # noqa: E402
from src.rag import index_base_knowledge, search  # noqa: E402
from src.tools import available_tools  # noqa: E402
from src.tools.knowledge import search_knowledge  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8")
QUESTIONS = [json.loads(x) for x in Path("evals/questions.jsonl").read_text(encoding="utf-8").splitlines()]


def show(name, marks, seconds):
    print(f"## {name}: {sum(marks)}/{len(marks)}, {sum(seconds) / len(seconds):.1f} s each", flush=True)


def route():
    for name in ("classify", "reformulate + classify"):
        marks, seconds = [], []
        for x in QUESTIONS:
            state, t = AgentState(input=x["q"]), time.time()
            if name != "classify":
                state.reformulated_input = nodes.reformulate_query(state)["reformulated_input"]
            got = nodes.classify_input(state)["input_type"]
            seconds.append(time.time() - t)
            marks.append(got == x["route"])
            changed = state.reformulated_input if state.reformulated_input != x["q"] else ""
            if not marks[-1] or changed:
                print(f"{'ok ' if marks[-1] else 'BAD'} {x['q']} -> {got} {changed and '| ' + changed}", flush=True)
        show(name, marks, seconds)


def agent():
    marks, seconds = [], []
    llm = get_llm().bind_tools([search_knowledge, *available_tools()])
    for x in QUESTIONS:
        t = time.time()
        if nodes.is_small_talk(x["q"]):
            got = "small_talk"
        else:
            r = llm.invoke([SystemMessage(nodes.SYSTEM_PROMPT), HumanMessage(x["q"])])
            got = r.tool_calls[0]["name"] if r.tool_calls else "no tool"
        seconds.append(time.time() - t)
        good = {"small_talk": ["small_talk", "no tool"], "question": ["search_knowledge"]}.get(x["route"], x.get("tools"))
        marks.append(got in good)
        args = r.tool_calls[0]["args"] if got not in ("small_talk", "no tool") else ""
        print(f"{'ok ' if marks[-1] else 'BAD'} {x['q']} -> {got} {args}", flush=True)
    show("one agent", marks, seconds)


def searching():
    index_base_knowledge()
    questions = [x for x in QUESTIONS if x["route"] == "question"]
    for name in ("question", "reformulated", "question + plan"):
        marks, seconds = [], []
        for x in questions:
            state, t = AgentState(input=x["q"]), time.time()
            text = x["q"]
            if name == "reformulated":
                text = nodes.reformulate_query(state)["reformulated_input"]
            if name == "question + plan":
                text += " " + nodes.plan_step(state)["plan"]
            best, score = search(text)[0]
            seconds.append(time.time() - t)
            if x["source"]:
                marks.append(x["source"] in best.metadata["source"])
                if not marks[-1]:
                    print(f"BAD {x['q']} -> {best.metadata['source']}")
            print(f"    {score:.2f} {x['q'][:50]}", flush=True)
        show(f"search with {name}", marks, seconds)
    marks, seconds = [], []
    for x in questions:
        for right in (True, False):
            other = next(y for y in reversed(questions) if y["source"] and y["source"] != x["source"])
            passage = search(x["q"] if right else other["q"])[0][0].page_content
            t = time.time()
            rejected = nodes.grade_documents(AgentState(input=x["q"], context=passage))["web_search_needed"]
            seconds.append(time.time() - t)
            useful = right and bool(x["source"])
            marks.append(rejected != useful)
            if not marks[-1]:
                print(f"BAD {'useful passage rejected' if useful else 'useless passage kept'}: {x['q']}", flush=True)
    show("grade", marks, seconds)


if __name__ == "__main__":
    {"route": route, "agent": agent, "search": searching}[sys.argv[1]]()
