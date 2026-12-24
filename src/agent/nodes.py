"""Steps of the agent graph."""

import re
from typing import Literal

from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
from pydantic import BaseModel, Field

from src.agent.state import AgentState
from src.llm import ask, get_fast_llm, get_llm
from src.prompts import SYSTEM_PROMPT, load_prompt
from src.rag import search
from src.tools import available_tools
from src.training_sheet import plain
from src.utils.logger import agent_logger

MAX_TOOL_CALLS = 3
MIN_SIMILARITY = 0.0  # set by the measurement in evals/

# A message is small talk without asking a model when it has only these words.
SMALL_TALK = set(
    """hi hey hello hola there greetings good morning afternoon evening night
    thanks thank you thx so much very a lot bye goodbye cya see ok okay cool great nice
    szia sziasztok szevasz hello hali udv jo reggelt napot estet ejszakat
    koszi koszonom koszonjuk szepen nagyon rendben oke szuper viszlat""".split()
)


class Route(BaseModel):
    """What kind of message this is."""

    input_type: Literal["small_talk", "command", "question"]


class Reformulation(BaseModel):
    """The clarified question, or the original one."""

    reformulated: str
    was_changed: bool


class Grade(BaseModel):
    """Whether the passage helps to answer the question."""

    score: Literal["yes", "no"] = Field(description="Relevance score 'yes' or 'no'")


def text_of(content) -> str:
    """Text of a model answer. Gemini can return a list of parts."""
    if isinstance(content, str):
        return content
    parts = [p.get("text", "") if isinstance(p, dict) else str(p) for p in content or []]
    return "".join(parts)


def reformulate_query(state: AgentState) -> dict:
    """Clarify a vague question."""
    try:
        result = ask(Reformulation, f"{load_prompt('reformulate')}\nInput: {state.input}")
        return {"reformulated_input": result.reformulated}
    except Exception as e:
        agent_logger.warning(f"Reformulate failed, using the original question: {e}")
        return {"reformulated_input": state.input}


def is_small_talk(text: str) -> bool:
    words = re.findall(r"[a-z]+", plain(text))
    return 0 < len(words) <= 6 and all(w in SMALL_TALK for w in words)


def classify_input(state: AgentState) -> dict:
    """Decide between small talk, a general question, and work with data or tools."""
    if is_small_talk(state.input):
        return {"input_type": "small_talk"}
    question = state.reformulated_input or state.input
    try:
        prompt = load_prompt("classify").replace("{question}", question)
        return {"input_type": ask(Route, prompt).input_type}
    except Exception as e:
        # The agent has every tool, so it is the safe choice.
        agent_logger.warning(f"Classification failed, using the agent: {e}")
        return {"input_type": "command"}


def generate_small_talk(state: AgentState) -> dict:
    """Short answer to a greeting, without tools."""
    system = "You are a friendly powerlifting coach assistant. Reply to the greeting in one short sentence, in the user's language."
    response = get_fast_llm().invoke([SystemMessage(system), HumanMessage(state.input)])
    return {"answer": text_of(response.content)}


def plan_step(state: AgentState) -> dict:
    """List what to look for."""
    prompt = load_prompt("plan").replace("{question}", state.input)
    return {"plan": text_of(get_llm().invoke(prompt).content)}


def retrieve(state: AgentState) -> dict:
    """Find passages in the user's files and in the uploads of this chat."""
    question = state.reformulated_input or state.input
    found = search(f"{question} {state.plan}".strip())
    if state.chat_store:
        found = [*search(question, state.chat_store, k=3), *found]
    found = [(doc, score) for doc, score in found if score >= MIN_SIMILARITY]

    passages, sources = [], []
    for number, (doc, score) in enumerate(found, 1):
        title = doc.metadata["source"]
        place = doc.metadata.get("place", "")
        passages.append(f"[{number}] {title}{f', {place}' if place else ''}\n{doc.page_content}")
        sources.append(
            {
                "kind": doc.metadata.get("kind", "upload"),
                "title": title,
                "place": place,
                "text": doc.page_content,
                "score": round(score, 2),
            }
        )
    return {
        "context": "\n\n".join(passages),
        "sources": sources,
        "web_search_needed": not passages,
    }


def grade_documents(state: AgentState) -> dict:
    """Check whether the passages fit the question."""
    if state.web_search_needed or not state.context.strip():
        return {"web_search_needed": True}
    try:
        prompt = f"{load_prompt('grade')}\n\nRetrieved document:\n{state.context}\n\nUser question: {state.input}"
        return {"web_search_needed": ask(Grade, prompt).score == "no"}
    except Exception as e:
        agent_logger.warning(f"Grading failed, using the passages: {e}")
        return {"web_search_needed": False}


def generate(state: AgentState) -> dict:
    """Answer a general question from the passages."""
    *earlier, question = state.chat_history
    messages = [
        SystemMessage(SYSTEM_PROMPT),
        *earlier,
        HumanMessage(f"Passages:\n{state.context}\n\nQuestion: {question.content}"),
    ]
    return {"answer": text_of(get_llm().invoke(messages).content)}


def agent_with_tools(state: AgentState) -> dict:
    """Call a tool or write the answer."""
    turn = []
    for message in reversed(state.chat_history):
        if isinstance(message, HumanMessage):
            break
        turn.append(message)
    llm = get_llm()
    if sum(isinstance(m, ToolMessage) for m in turn) < MAX_TOOL_CALLS:
        llm = llm.bind_tools(available_tools())

    response = llm.invoke([SystemMessage(SYSTEM_PROMPT), *state.chat_history])
    if response.tool_calls:
        agent_logger.info(f"Tools: {[t['name'] for t in response.tool_calls]}")
        return {"chat_history": [response]}
    return {"chat_history": [response], "answer": text_of(response.content)}
