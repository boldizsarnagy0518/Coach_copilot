"""A file from the chat is added to the documents of this chat."""

from contextlib import nullcontext
from types import SimpleNamespace

import src.app as ui_app
from nicegui.elements.upload_files import SmallFileUpload
from nicegui.events import UploadEventArguments


async def test_uploaded_text_reaches_the_chat_store(monkeypatch):
    added = []
    store = SimpleNamespace(add_documents=added.extend)
    monkeypatch.setattr(ui_app, "ui", SimpleNamespace(label=lambda *_: SimpleNamespace(classes=lambda *_: None), notify=lambda *_, **__: None))
    event = UploadEventArguments(
        sender=None, client=None, file=SmallFileUpload(name="notes.md", content_type="text/markdown", _data=b"Pause every rep.")
    )
    state = ui_app.SessionState(chat_store=store)
    await ui_app.handle_upload(event, nullcontext(), state)
    assert [d.page_content for d in added] == ["Pause every rep."]
    assert added[0].metadata["source"] == "notes.md"
