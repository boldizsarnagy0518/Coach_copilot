"""A file from the chat is added to the documents of this chat."""

from types import SimpleNamespace

from nicegui.elements.upload_files import SmallFileUpload

from src.app import add_upload


async def test_uploaded_text_reaches_the_chat_store(monkeypatch):
    async def directly(function, *args):
        return function(*args)

    monkeypatch.setattr("src.app.background.io_bound", directly)
    added = []
    file = SmallFileUpload(name="notes.md", content_type="text/markdown", _data=b"Pause every rep.")
    assert await add_upload(file, SimpleNamespace(add_documents=added.extend)) == 1
    assert [(d.page_content, d.metadata["source"]) for d in added] == [("Pause every rep.", "notes.md")]
