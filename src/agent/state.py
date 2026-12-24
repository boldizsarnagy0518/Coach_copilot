"""State of one run of the agent graph."""

from typing import Annotated, Any

from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages
from pydantic import BaseModel, ConfigDict, Field


class AgentState(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    input: str = Field(description="The user's question")
    reformulated_input: str = ""
    input_type: str = Field(default="command", description="small_talk, command or question")
    plan: str = ""
    # add_messages appends. Without it, a tool result replaces the whole conversation.
    chat_history: Annotated[list[BaseMessage], add_messages] = Field(default_factory=list)
    context: str = Field(default="", description="Passages found for a question")
    sources: list[dict] = Field(default_factory=list, description="Where the passages come from")
    web_search_needed: bool = False
    chat_store: Any = Field(default=None, description="Documents uploaded in this chat")
    answer: str = ""
