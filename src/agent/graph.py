"""The agent graph: the model calls tools until it can answer."""

from datetime import date

from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode
from langgraph.prebuilt.tool_node import ToolInvocationError

from src.evidence import is_greeting
from src.llm import get_llm
from src.prompts import SYSTEM_PROMPT
from src.tools import ALL_TOOLS, available_tools
from src.utils.logger import agent_logger

MAX_TOOL_CALLS = 4
REMINDER = (
    "You did not call a tool. Call the tool that has the answer now, for example search_knowledge. "
    "Only if the message is not a question, reply with one short sentence."
)


def calls_this_turn(messages: list) -> int:
    count = 0
    for message in reversed(messages):
        if isinstance(message, HumanMessage):
            break
        count += isinstance(message, ToolMessage)
    return count


def agent(state: MessagesState) -> dict:
    """Call a tool or write the answer."""
    llm = get_llm()
    if calls_this_turn(state["messages"]) < MAX_TOOL_CALLS:
        llm = llm.bind_tools(available_tools())
    # The start of the prompt is the same all day, so Ollama can reuse it.
    system = SystemMessage(f"{SYSTEM_PROMPT}\nToday is {date.today():%A, %Y-%m-%d}.")
    messages = [system, *state["messages"]]
    text = next(m.content for m in reversed(messages) if isinstance(m, HumanMessage))
    response = llm.invoke(messages)
    if not response.tool_calls and not calls_this_turn(messages) and not is_greeting(text):
        # Small models sometimes answer from memory, or write the call as text. Ask once more.
        agent_logger.info("No tool was called. Asking once more.")
        response = llm.invoke([*messages, HumanMessage(REMINDER)])
    if response.tool_calls:
        agent_logger.info(f"Tools: {[t['name'] for t in response.tool_calls]}")
    return {"messages": [response]}


def tool_error(error: Exception) -> str:
    """Tell the model what went wrong, without internal details."""
    if isinstance(error, ToolInvocationError):  # the model gave a wrong input and can correct it
        return f"Error: {error.message}"
    agent_logger.warning(f"Tool failed: {type(error).__name__}: {error}")
    return f"Error: the tool failed ({type(error).__name__}). Tell the user that it did not work."


def build_graph():
    graph = StateGraph(MessagesState)
    graph.add_node("agent", agent)
    graph.add_node("tools", ToolNode(ALL_TOOLS, handle_tool_errors=tool_error))
    graph.add_edge(START, "agent")
    graph.add_conditional_edges(
        "agent", lambda s: "tools" if s["messages"][-1].tool_calls else END, ["tools", END]
    )
    graph.add_edge("tools", "agent")
    return graph.compile()


if __name__ == "__main__":
    # Draws agent_graph.png from the code. Sends only the step names to mermaid.ink.
    build_graph().get_graph().draw_mermaid_png(output_file_path="agent_graph.png")
