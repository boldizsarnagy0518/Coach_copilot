"""Runs one question through the agent graph."""

from collections.abc import Callable
from dataclasses import dataclass, field

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from src.agent.graph import build_graph
from src.athlete import run_config
from src.evidence import is_write_request
from src.tools.calculators import IN_HUNGARIAN


HISTORY = 10  # earlier messages that the model sees


def text_of(content) -> str:
    """Text of a model answer. Gemini can return a list of parts."""
    if isinstance(content, str):
        return content
    return "".join(p.get("text", "") if isinstance(p, dict) else str(p) for p in content or [])


@dataclass
class Reply:
    """The answer and what it is based on."""

    question: str = ""
    answer: str = ""
    tools: list[str] = field(default_factory=list)
    sources: list[dict] = field(default_factory=list)
    updates: list[dict] = field(default_factory=list)  # proposed changes, not written yet

    @property
    def not_written(self) -> str:
        """What the user has to know when they wanted to save something, but there is no proposal."""
        if self.updates:
            return ""
        if tried := [t for t in self.tools if t in WRITING]:
            return WRITING[tried[0]]
        return "Nothing is written. The model proposed no change." if is_write_request(self.question) else ""


# Tools that propose something to write. Nothing is written before the user confirms.
WRITING = {
    "update_training_cell": "Nothing is written. Name the exercise, the week and the new value.",
    "log_rpe": "Nothing is saved. Name the exercise, the weight, the reps and the RPE.",
    "record_meet_result": "Nothing is saved. Name the meet, the date and the three lifts.",
}


# Titles for tools whose result is a short text.
TITLES = {
    "list_training_sheets": "Training blocks",
    "get_rpe_history": "RPE log",
    "get_meet_results": "Meet results",
    "calculate_e1rm": "Calculator",
    "calculate_training_weight": "Calculator",
    "calculate_ipf_gl": "Calculator",
    "calculate_plates": "Calculator",
    "competition_countdown": "Calculator",
    "search_web": "Web search",
    "load_youtube_transcript": "YouTube transcript",
}


def read_tool_message(message: ToolMessage, reply: Reply) -> None:
    """Keep what a tool found, so the interface can show it next to the answer."""
    reply.tools.append(message.name)
    artifact = message.artifact or {}
    if "update" in artifact and artifact["update"] not in reply.updates:
        reply.updates.append(artifact["update"])
    failed = message.status == "error" or message.content.startswith("Error") and IN_HUNGARIAN not in message.content
    sources = artifact.get("sources", [])
    if not sources and not failed and message.name in TITLES:
        sources = [{"kind": "tool", "title": TITLES[message.name], "text": message.content}]
    reply.sources += sources


async def chat(
    user_input: str,
    athlete: str,
    uploads=None,
    chat_history: list[tuple[str, str]] | None = None,
    on_step: Callable[[str], None] | None = None,
) -> Reply:
    """Answer one question.

    Args:
        athlete: The logged-in athlete. Every tool works on this athlete's data only.
        uploads: Vector store with the documents uploaded in this chat.
        chat_history: Earlier messages as ("human" | "ai", text).
        on_step: Called with the name of each finished step: agent or tools.
    """
    if not athlete:
        raise PermissionError("No athlete is logged in.")

    kinds = {"human": HumanMessage, "ai": AIMessage}
    earlier = [kinds[role](text) for role, text in (chat_history or [])[-HISTORY:]]
    reply = Reply(question=user_input)
    async for event in build_graph().astream(
        {"messages": [*earlier, HumanMessage(user_input)]},
        config=run_config(athlete, uploads, user_input),
        stream_mode="updates",
    ):
        for step, update in event.items():
            for message in update["messages"]:
                if isinstance(message, ToolMessage):
                    read_tool_message(message, reply)
                elif not message.tool_calls:
                    reply.answer = text_of(message.content)
                    if message.response_metadata.get("done_reason") == "length":
                        reply.answer += " … (This answer was cut.)"
            if on_step:
                on_step(step)
    return reply
