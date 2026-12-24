"""Small stand-ins for Google Sheets and the chat model."""

import re

from langchain_core.messages import AIMessage


def _cell(ref: str) -> tuple[int, int]:
    letters, digits = re.fullmatch(r"([A-Z]+)(\d+)", ref.upper()).groups()
    col = 0
    for ch in letters:
        col = col * 26 + ord(ch) - 64
    return int(digits) - 1, col - 1


class _Value:
    def __init__(self, value):
        self.value = value


class FakeWorksheet:
    def __init__(self, title, rows):
        self.title, self.rows, self.writes = title, [list(r) for r in rows], []

    def get_all_values(self):
        return [list(r) for r in self.rows]

    def acell(self, ref):
        r, c = _cell(ref)
        return _Value(self.rows[r][c] if r < len(self.rows) and c < len(self.rows[r]) else None)

    def update_acell(self, ref, value):
        self.writes.append((ref, value))
        r, c = _cell(ref)
        self.rows[r][c] = value


class FakeSpreadsheet:
    def __init__(self, title, tabs):
        self.title, self.id = title, f"id-{title}"
        self.tabs = [FakeWorksheet(t, rows) for t, rows in tabs.items()]
        self.sheet1 = self.tabs[0]

    def worksheets(self):
        return self.tabs

    def worksheet(self, title):
        return next(t for t in self.tabs if t.title == title)


class FakeClient:
    def __init__(self, sheets):
        self.sheets = sheets

    def openall(self, title=None):
        return [s for s in self.sheets if title is None or s.title == title]

    def open(self, title):
        return self.openall(title)[0]

    def open_by_key(self, key):
        return next(s for s in self.sheets if s.id == key)


class ScriptedLLM:
    """Returns prepared messages in order and records what it was asked."""

    def __init__(self, *replies):
        self.replies, self.calls, self.bound = list(replies), [], []

    def bind_tools(self, tools, **_):
        self.bound.append([t.name for t in tools])
        return self

    def with_structured_output(self, schema):
        self.schema = schema
        return self

    def invoke(self, messages, *_, **__):
        self.calls.append(list(messages))
        reply = self.replies.pop(0)
        if isinstance(reply, dict):
            return self.schema(**reply)
        return reply if isinstance(reply, AIMessage) else AIMessage(content=reply)


def tool_call(name, args=None, id="call-1"):
    return AIMessage(content="", tool_calls=[{"name": name, "args": args or {}, "id": id}])
