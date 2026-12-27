"""The agent graph: the model calls tools until it can answer."""

from datetime import date

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode
from langgraph.prebuilt.tool_node import ToolInvocationError

from src.evidence import is_hungarian, is_question, is_write_request
from src.llm import get_llm
from src.prompts import RPE_CHART_PROMPT, SYSTEM_PROMPT
from src.tools import ALL_TOOLS, available_tools
from src.tools.calculators import IN_HUNGARIAN, RPE_CHART_TOOLS
from src.training_sheet import week_in
from src.utils.logger import agent_logger

MAX_TOOL_CALLS = 4


def calls_this_turn(messages: list) -> int:
    count = 0
    for message in reversed(messages):
        if isinstance(message, HumanMessage):
            break
        count += isinstance(message, ToolMessage)
    return count


def estimate(message, question: str) -> str:
    """The calculator's own sentence, if the last step used the RPE chart.

    A small model leaves out the method, or guesses a weight when the chart has none.
    """
    if not isinstance(message, ToolMessage) or IN_HUNGARIAN not in message.content:
        return ""
    return message.content.removeprefix("Error: ").split(IN_HUNGARIAN)[is_hungarian(question)]


def agent(state: MessagesState) -> dict:
    """Call a tool or write the answer."""
    llm = get_llm()
    # The model hears about the RPE chart only after the user wrote "RPE". It disturbed other questions.
    rpe_chart = any("rpe" in m.content.lower() for m in state["messages"] if isinstance(m, HumanMessage))
    if calls_this_turn(state["messages"]) < MAX_TOOL_CALLS:
        llm = llm.bind_tools(available_tools(rpe_chart))
    # The start of the prompt is the same all day, so Ollama can reuse it.
    system = SystemMessage(f"{RPE_CHART_PROMPT if rpe_chart else SYSTEM_PROMPT}\nToday is {date.today():%A, %Y-%m-%d}.")
    messages = [system, *state["messages"]]
    text = next(m.content for m in reversed(messages) if isinstance(m, HumanMessage))
    ready = estimate(messages[-1], text)
    if ready and messages[-1].content.startswith("Error"):
        return {"messages": [AIMessage(ready)]}
    response = llm.invoke(messages)
    if ready and not response.tool_calls:
        response = AIMessage(ready)
    if not response.tool_calls and not calls_this_turn(messages) and is_question(text):
        # Small models sometimes answer from memory, or write the call as text.
        # The user's data comes first, so the app picks a tool itself.
        if week := week_in(text):
            call = {"name": "read_training_sheet", "args": {"week": week}, "id": "app"}
        else:
            call = {"name": "search_knowledge", "args": {"query": text}, "id": "app"}
        response = AIMessage("", tool_calls=[call])
    elif not response.tool_calls and not calls_this_turn(messages) and is_write_request(text) and len(messages) > 2:
        # In a longer chat a small model can copy its last "press the button" without a proposal.
        # Without the earlier messages there is nothing to copy.
        again = llm.invoke([system, HumanMessage(text)])
        response = again if again.tool_calls else response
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
    graph.add_node("tools", ToolNode([*ALL_TOOLS, *RPE_CHART_TOOLS], handle_tool_errors=tool_error))
    graph.add_edge(START, "agent")
    graph.add_conditional_edges(
        "agent", lambda s: "tools" if s["messages"][-1].tool_calls else END, ["tools", END]
    )
    graph.add_edge("tools", "agent")
    return graph.compile()


if __name__ == "__main__":
    # Draws agent_graph.png from the code. Sends only the step names to mermaid.ink.
    build_graph().get_graph().draw_mermaid_png(output_file_path="agent_graph.png")
