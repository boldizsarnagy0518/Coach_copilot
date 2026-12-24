"""The agent graph."""

from langgraph.graph import END, StateGraph
from langgraph.prebuilt import ToolNode

from src.agent import nodes
from src.agent.state import AgentState
from src.tools import ALL_TOOLS
from src.utils.logger import agent_logger


def tool_error(error: Exception) -> str:
    """Tell the model that a tool failed, without internal details."""
    agent_logger.warning(f"Tool failed: {type(error).__name__}: {error}")
    return f"Error: the tool failed ({type(error).__name__}). Tell the user that it did not work."


def build_graph():
    graph = StateGraph(AgentState)
    graph.add_node("reformulate", nodes.reformulate_query)
    graph.add_node("classify", nodes.classify_input)
    graph.add_node("small_talk", nodes.generate_small_talk)
    graph.add_node("plan", nodes.plan_step)
    graph.add_node("retrieve", nodes.retrieve)
    graph.add_node("grade_documents", nodes.grade_documents)
    graph.add_node("generate", nodes.generate)
    graph.add_node("agent", nodes.agent_with_tools)
    graph.add_node(
        "tools", ToolNode(ALL_TOOLS, messages_key="chat_history", handle_tool_errors=tool_error)
    )

    graph.set_entry_point("reformulate")
    graph.add_edge("reformulate", "classify")
    graph.add_conditional_edges(
        "classify",
        lambda s: s.input_type,
        {"small_talk": "small_talk", "command": "agent", "question": "plan"},
    )
    graph.add_edge("small_talk", END)
    graph.add_edge("plan", "retrieve")
    graph.add_edge("retrieve", "grade_documents")
    graph.add_conditional_edges(
        "grade_documents",
        lambda s: "agent" if s.web_search_needed else "generate",
        ["agent", "generate"],
    )
    graph.add_edge("generate", END)
    # The agent answers itself when it has no more tool calls.
    graph.add_conditional_edges(
        "agent", lambda s: END if s.answer else "tools", ["tools", END]
    )
    graph.add_edge("tools", "agent")
    return graph.compile()
