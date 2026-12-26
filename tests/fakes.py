"""Small stand-ins for Google Sheets and the chat model."""

from langchain_core.messages import AIMessage

from src.demo import DemoClient as FakeClient  # noqa: F401
from src.demo import DemoSpreadsheet, DemoWorksheet


class RecordingWorksheet(DemoWorksheet):
    def __init__(self, title, rows):
        super().__init__(title, rows)
        self.writes = []

    def update_acell(self, ref, value):
        self.writes.append((ref, value))
        super().update_acell(ref, value)


class FakeSpreadsheet(DemoSpreadsheet):
    def __init__(self, title, tabs):
        super().__init__(title, {})
        self.tabs = [RecordingWorksheet(name, rows) for name, rows in tabs.items()]
        self.sheet1 = self.tabs[0]


class ScriptedLLM:
    """Returns prepared messages in order and records what it was asked."""

    def __init__(self, *replies):
        self.replies, self.calls, self.bound = list(replies), [], []

    def bind_tools(self, tools, **_):
        self.bound.append([t.name for t in tools])
        return self

    def invoke(self, messages, *_, **__):
        self.calls.append(list(messages))
        reply = self.replies.pop(0)
        return reply if isinstance(reply, AIMessage) else AIMessage(content=reply)


def tool_call(name, args=None, id="call-1"):
    return AIMessage(content="", tool_calls=[{"name": name, "args": args or {}, "id": id}])


def propose(tool, args: dict, config: dict):
    """Call a tool like the graph does. The message carries the proposal for the confirm card."""
    return tool.invoke({"name": tool.name, "args": args, "id": "1", "type": "tool_call"}, config=config)
