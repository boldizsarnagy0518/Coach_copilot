"""Runs one question through the agent graph."""

from collections.abc import Callable
from dataclasses import dataclass, field

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from src.agent.graph import build_graph
from src.athlete import run_config


@dataclass
class Reply:
    """The answer and what it is based on."""

    answer: str = ""
    route: str = ""
    steps: list[str] = field(default_factory=list)
    tools: list[str] = field(default_factory=list)
    sources: list[dict] = field(default_factory=list)
    updates: list[dict] = field(default_factory=list)


async def chat(
    user_input: str,
    athlete: str,
    chat_store=None,
    chat_history: list[tuple[str, str]] | None = None,
    on_step: Callable[[str], None] | None = None,
) -> Reply:
    """Answer one question.

    Args:
        athlete: The logged-in athlete. Every tool works on this athlete's data only.
        chat_store: Documents uploaded in this chat.
        chat_history: Earlier messages as ("human" | "ai", text).
        on_step: Called with the name of each finished step.
    """
    if not athlete:
        raise PermissionError("No athlete is logged in.")

    kinds = {"human": HumanMessage, "ai": AIMessage}
    messages = [kinds[role](text) for role, text in chat_history or []]
    inputs = {
        "input": user_input,
        "chat_history": [*messages, HumanMessage(user_input)],
        "chat_store": chat_store,
    }

    reply = Reply()
    async for event in build_graph().astream(
        inputs, config=run_config(athlete), stream_mode="updates"
    ):
        for step, update in event.items():
            update = update or {}
            reply.steps.append(step)
            reply.route = update.get("input_type", reply.route)
            reply.answer = update.get("answer", reply.answer)
            reply.sources += update.get("sources", [])
            for message in update.get("chat_history", []):
                if isinstance(message, ToolMessage):
                    reply.tools.append(message.name)
                    artifact = message.artifact or {}
                    reply.sources += artifact.get("sources", [])
                    if "update" in artifact:
                        reply.updates.append(artifact["update"])
            if on_step:
                on_step(step)
    return reply
