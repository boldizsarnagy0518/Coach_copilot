"""The interface: the training block on one side, questions about it on the other."""

import re
import tempfile
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from html import escape
from pathlib import Path

from fastapi import Response
from nicegui import app, run as background
from nicegui import ui

from src.agent.runner import Reply, chat
from src.auth import LoginGuard, athlete_pins, storage_secret
from src.config import settings
from src.evidence import source_line, used_rows
from src.llm import model_problem
from src.rag import create_chat_vectorstore, index_base_knowledge, load_pdf, load_text
from src.sheet_view import block_html
from src.tools.meet_tracker import meet_text, save_meet_result
from src.tools.rpe_logger import save_set, set_text
from src.tools.sheets import apply_cell_update, load_grid, open_athlete_sheet, why_no_sheet
from src.utils.logger import app_logger

MAX_CHATS = 10
SHEET_TIMEOUT = 30  # seconds to wait for Google Sheets when the page opens
STYLE = Path(__file__).with_name("style.css")
STEPS = {
    "agent": "The model is working",
    "tools": "Reading the data",
}
# What the confirm button calls. Nothing else in the app writes athlete data.
WRITERS = {"sheet": apply_cell_update, "rpe": save_set, "meet": save_meet_result}
guard = LoginGuard()


def safe_markdown(text: str) -> str:
    """Model answers can repeat text from sheets or web pages, so HTML is never passed on."""
    text = text.replace("<", "&lt;")
    return re.sub(r"(\]\(\s*)(?:javascript|data|vbscript):", r"\1", text, flags=re.I)


# --- saved chats


@dataclass
class ChatState:
    """One conversation of one athlete."""

    athlete: str = ""
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])
    messages: list[dict] = field(default_factory=list)
    uploads: object = None


def _chats_key() -> str:
    """Two athletes can use one browser, so each has a separate list of chats."""
    return f"chats:{app.storage.user.get('athlete_name', '')}"


def saved_chats() -> list[dict]:
    """Saved chats of the logged-in athlete in this browser."""
    return app.storage.user.get(_chats_key(), [])


def save_chat(state: ChatState) -> None:
    chat_data = {
        "id": state.id,
        "name": state.messages[0]["content"][:40],
        "messages": state.messages,
        "updated_at": datetime.now().isoformat(),
    }
    others = [c for c in saved_chats() if c["id"] != state.id]
    app.storage.user[_chats_key()] = [chat_data, *others][:MAX_CHATS]


# --- page parts


def page_style() -> None:
    ui.add_css(STYLE)
    ui.dark_mode(app.storage.user.get("dark", True))


def button(text: str = "", on_click=None, icon: str | None = None, main: bool = False):
    """color=None keeps the colours of style.css."""
    b = ui.button(text, on_click=on_click, icon=icon, color=None)
    return b.props("unelevated" if main else "flat").classes("main-button" if main else "plain-button")


def theme_button() -> None:
    def switch():
        app.storage.user["dark"] = not app.storage.user.get("dark", True)
        ui.navigate.reload()

    dark = app.storage.user.get("dark", True)
    button("Light" if dark else "Dark", switch, icon="light_mode" if dark else "dark_mode")


def check_model() -> None:
    """Say what is missing, once the page is open. A missing server can take seconds to notice."""
    place = ui.element("div")

    async def check():
        if problem := await background.io_bound(model_problem):
            with place:
                ui.label(problem).classes("banner problem").props("role=alert")

    ui.timer(0.1, check, once=True)


@ui.page("/", title="Coach Copilot")
def login_page():
    page_style()
    names = sorted(athlete_pins())

    def enter(name: str):
        app.storage.user["athlete_name"] = name
        ui.navigate.to("/chat")

    with ui.element("div").classes("login"):
        ui.html("<h1>Coach Copilot</h1>", sanitize=False)
        ui.label("Ask about a training block and see the sheet rows behind every answer.")
        if settings.demo:
            ui.label("Demo: both athletes and all their numbers are invented. Choose one.").classes("quiet")
            for name in names:
                button(f"Open as {name}", lambda n=name: enter(n), main=True)
        elif not names:
            ui.label("No athlete can log in yet. Add ATHLETE_PINS to the .env file and restart the app.")
            ui.label("To try the app without any setup, run: uv run coach-demo").classes("quiet")
        else:
            athlete = ui.select(names, label="Athlete", value=names[0] if len(names) == 1 else None).props("outlined")
            pin = ui.input("PIN", password=True).props("outlined autocomplete=off")

            def log_in():
                if problem := guard.try_pin(athlete.value, pin.value):
                    ui.notify(problem, color="negative")
                    pin.value = ""
                    return
                enter(athlete.value)

            pin.on("keydown.enter", log_in)
            button("Log in", log_in, main=True)
        check_model()


def show_view(work, view: dict, sheet: bool) -> None:
    """On a narrow screen only one side is visible. A wide screen always shows both."""
    work.classes(add="show-sheet") if sheet else work.classes(remove="show-sheet")
    for name, element in view.items():
        chosen = (name == "sheet") == sheet
        element.props(f"aria-pressed={str(chosen).lower()}")
        element.classes(add="chosen") if chosen else element.classes(remove="chosen")


class SheetPanel:
    """The training block. Marks the cells behind the last answer."""

    def __init__(self, athlete: str):
        self.athlete, self.titles, self.title, self.grid = athlete, [], "", []
        self.used: set[str] = set()
        self.html = None

    async def load(self, title: str = "") -> None:
        def read():
            spreadsheet = open_athlete_sheet(self.athlete)
            if not spreadsheet:
                return [], "", []
            return [w.title for w in spreadsheet.worksheets()], *load_grid(spreadsheet, title)

        self.titles, self.title, self.grid = await background.io_bound(read)

    def draw(self) -> None:
        if self.html is None:
            self.html = ui.html("", sanitize=False)
        if not self.titles:
            self.html.content = f"<p>{escape(why_no_sheet(self.athlete))}</p>"
        else:
            self.html.content = block_html(self.title, self.grid, self.used)

    async def show(self, sheet: str, refs: list[str]) -> None:
        """Mark cells and bring the last one into view."""
        if sheet != self.title:
            await self.load(sheet)
        self.used = set(refs)
        self.draw()
        if refs:
            ui.run_javascript(
                f"setTimeout(() => document.getElementById('cell-{refs[-1]}')"
                "?.scrollIntoView({block: 'center', inline: 'center'}), 120)"
            )


@ui.page("/chat", title="Coach Copilot", response_timeout=SHEET_TIMEOUT)
@ui.page("/chat/{chat_id}", title="Coach Copilot", response_timeout=SHEET_TIMEOUT)
async def chat_page(chat_id: str = ""):
    athlete = app.storage.user.get("athlete_name", "")
    if athlete not in athlete_pins():
        ui.navigate.to("/")
        return
    page_style()

    state = ChatState(athlete=athlete)
    for saved in saved_chats():
        if saved["id"] == chat_id:
            state.id, state.messages = saved["id"], saved["messages"]

    panel = SheetPanel(athlete)
    try:
        await panel.load()
    except Exception as e:
        app_logger.warning(f"Could not read the sheet: {e}")

    def log_out():
        app.storage.user.pop("athlete_name", None)
        ui.navigate.to("/")

    with ui.element("div").classes("app"):
        with ui.element("header").classes("top"):
            ui.html(f"<h1>{escape(athlete)}</h1>", sanitize=False)
            if panel.titles:

                async def change_block(e):
                    if e.value != panel.title:
                        await panel.show(e.value, [])

                blocks = ui.select(panel.titles, value=panel.title, label="Block", on_change=change_block)
                blocks.props("dense outlined options-dense").style("min-width: 110px")
            ui.element("div").classes("grow")
            with ui.element("div").classes("switch"):
                view = {"questions": button("Questions", lambda: show_view(work, view, False))}
                view["sheet"] = button("Sheet", lambda: show_view(work, view, True))
            theme_button()
            button("Change athlete", log_out)

        with ui.element("div"):
            if settings.demo:
                ui.label("Demo: invented athlete and numbers. Your changes are gone after a restart.").classes("banner")
            check_model()

        work = ui.element("div").classes("work")
        work.view = view
        show_view(work, view, False)
        with work:
            with ui.element("section").classes("sheet").props('aria-label="Training block"'):
                panel.draw()
            with ui.element("section").classes("talk").props('aria-label="Questions"'):
                talk = Conversation(state, panel, work)
                talk.build()
    if state.messages:
        await talk.mark_last()


def card_text(update: dict) -> tuple[str, str, str, str]:
    """Title, description, change and button of the confirm card."""
    if update["kind"] == "rpe":
        return "Add this set to the RPE log?", update["notes"], set_text(update), "Write to the log"
    if update["kind"] == "meet":
        return "Add this meet result?", *meet_text(update), "Write to the log"
    change = f"{update['old'] or 'empty'} → {update['new']}"
    return f"Change {update['sheet']} {update['cell']}?", update["label"], change, "Write to the sheet"


class Conversation:
    """Questions, answers, and what each answer is based on."""

    def __init__(self, state: ChatState, panel: SheetPanel, work):
        self.state, self.panel, self.work, self.busy = state, panel, work, False

    def build(self) -> None:
        with ui.element("div").classes("talk-head"):
            ui.html("<h2>Questions</h2>", sanitize=False)
            if saved_chats():
                with button("Earlier"), ui.menu():
                    for saved in saved_chats():
                        ui.menu_item(saved["name"], lambda c=saved["id"]: ui.navigate.to(f"/chat/{c}"))
            button("New", lambda: ui.navigate.to("/chat"))
        self.log = ui.element("div").classes("log").props('aria-live="polite" id="log"')
        with self.log:
            if not self.state.messages:
                self.start = self.suggestions()
            for question, answer in zip(self.state.messages[::2], self.state.messages[1::2]):
                with ui.element("article").classes("turn"):
                    self.draw_question(question["content"])
                    self.draw_answer(question["content"], answer)
        with ui.element("div").classes("ask"):
            upload = ui.upload(on_upload=self.upload, auto_upload=True).props('accept=".pdf,.txt,.md"').classes("hidden")
            button(icon="attach_file", on_click=lambda: upload.run_method("pickFiles")).props(
                'aria-label="Add a PDF or text file to this chat"'
            )
            self.input = ui.input("Ask about the block, meets or technique").props("outlined dense")
            self.input.on("keydown.enter", self.ask)
            self.button = button("Ask", self.ask, main=True)

    def suggestions(self):
        examples = [
            "What did I squat in week 3?",
            "What are my competition PRs?",
            "Set the actual weight of my week 4 squat to 102.5",
        ]
        if settings.demo:
            examples.append("Mit mond a videó a felhúzás beállásáról?")
        box = ui.element("div").classes("start")
        with box:
            ui.label("Ask in English or Hungarian, for example:").classes("quiet")
            for text in examples:
                button(text, lambda t=text: self.ask(t)).props("align=left").classes("source-row")
        return box

    def draw_question(self, text: str) -> None:
        ui.label(text).classes("question")

    async def ask(self, text=None) -> None:
        question = (text if isinstance(text, str) else self.input.value or "").strip()
        if not question or self.busy:
            return
        self.busy = True
        self.button.disable()
        if not self.state.messages:
            self.start.delete()
        self.input.value = ""
        started = time.monotonic()
        step = {"text": STEPS["agent"]}
        with self.log, ui.element("article").classes("turn") as turn:
            self.draw_question(question)
            waiting = ui.label("").classes("quiet").props("role=status")
            clock = ui.timer(1.0, lambda: waiting.set_text(f"{step['text']}, {time.monotonic() - started:.0f} s"))
        self.scroll()
        try:
            reply = await chat(
                question,
                self.state.athlete,
                self.state.uploads,
                chat_history=[(m["role"], m["content"]) for m in self.state.messages],
                on_step=lambda name: step.update(text=STEPS["agent" if name == "tools" else "tools"]),
            )
        except Exception as e:
            app_logger.warning(f"No answer: {type(e).__name__}: {e}")
            with turn:
                hint = await background.io_bound(model_problem) or f"The model did not answer ({type(e).__name__})."
                ui.label(hint).classes("banner problem").props("role=alert")
            self.input.value = question
        else:
            message = self.message(question, reply)
            self.state.messages += [{"role": "human", "content": question}, message]
            save_chat(self.state)
            with turn:
                self.draw_answer(question, message, reply.updates, time.monotonic() - started)
            await self.mark(message)
        finally:
            clock.cancel()
            waiting.delete()
            self.busy = False
            self.button.enable()
            self.scroll()

    @staticmethod
    def message(question: str, reply: Reply) -> dict:
        return {
            "role": "ai",
            "content": reply.answer,
            "rows": used_rows(question, reply.sources),
            "other": [s for s in reply.sources if s["kind"] != "sheet"],
            "checked": source_line(question, reply.answer, reply.sources, bool(reply.updates)),
            "hint": reply.not_written,
        }

    def draw_answer(self, question: str, message: dict, updates: list[dict] = (), seconds: float = 0) -> None:
        ui.markdown(safe_markdown(message["content"])).classes("answer")
        for update in updates:
            self.draw_change(update)
        if message.get("hint"):
            ui.label(message["hint"]).classes("banner")
        if message.get("checked"):
            ui.label(message["checked"]).classes("quiet small")
        rows = message.get("rows", [])
        for row in rows[:4]:
            label = f"{row['sheet']} {row['ref']}: {row['text']}"
            button(label, lambda r=row: self.open_row(r)).props("align=left").classes("source-row small")
        if len(rows) > 4:
            button(f"Show all {len(rows)} rows in the sheet", lambda: self.mark(message, True)).props(
                "align=left"
            ).classes("source-row small")
        for source in message.get("other", []):
            place = f", {source['place']}" if source.get("place") else ""
            with ui.expansion(f"{source['title']}{place}").classes("w-full small").props("dense"):
                ui.label(source["text"]).classes("passage")
        if seconds:
            ui.label(f"{seconds:.0f} s").classes("quiet small")

    def draw_change(self, update: dict) -> None:
        """The confirm card. It is the only way to write to the sheet or to the logs."""
        title, label, change, action = card_text(update)
        with ui.element("div").classes("change") as box:
            ui.label(title).classes("question")
            if label:
                ui.label(label)
            ui.label(change).classes("values")
            ui.label("Nothing is written yet.").classes("quiet small")

            async def save():
                finish("Saving…")  # removes the buttons, so a second click cannot save twice
                try:
                    result = await background.io_bound(WRITERS[update["kind"]], self.state.athlete, update)
                    if update["kind"] == "sheet":
                        await self.panel.load(update["sheet"])
                        self.panel.draw()
                except Exception as e:
                    app_logger.warning(f"Not saved: {type(e).__name__}: {e}")
                    result = f"Not saved: {type(e).__name__}."
                finish(result)

            def finish(text: str):
                box.clear()
                with box:
                    ui.label(text).props("role=status")

            with ui.row():
                button(action, save, main=True)
                button("Do not write", lambda: finish("Not written."))

    async def open_row(self, row: dict) -> None:
        show_view(self.work, self.work.view, True)
        await self.panel.show(row["sheet"], [row["ref"]])

    async def mark(self, message: dict, open_sheet: bool = False) -> None:
        rows = message.get("rows", [])
        if open_sheet:
            show_view(self.work, self.work.view, True)
        if rows:
            sheet = rows[-1]["sheet"]
            await self.panel.show(sheet, [r["ref"] for r in rows if r["sheet"] == sheet])
        else:
            await self.panel.show(self.panel.title, [])

    async def mark_last(self) -> None:
        await self.mark(self.state.messages[-1])

    async def upload(self, event) -> None:
        if self.state.uploads is None:
            self.state.uploads = create_chat_vectorstore(self.state.id)
        try:
            count = await add_upload(event.file, self.state.uploads)
            ui.notify(f"{event.file.name} added to this chat ({count} passage{'s' if count != 1 else ''}).")
        except Exception as e:
            app_logger.warning(f"Upload failed: {type(e).__name__}: {e}")
            ui.notify(f"{event.file.name} could not be read.", color="negative")

    def scroll(self) -> None:
        ui.run_javascript("setTimeout(() => { const l = document.getElementById('log'); l.scrollTop = l.scrollHeight }, 80)")


async def add_upload(file, store) -> int:
    """Make a PDF or text file searchable in one chat."""
    data = await file.read()
    if file.name.lower().endswith(".pdf"):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "upload.pdf"
            path.write_bytes(data)
            docs = load_pdf(path, source=file.name)
    else:
        docs = load_text(data.decode("utf-8"), source=file.name)
    await background.io_bound(store.add_documents, docs)
    return len(docs)


@app.get("/health")
def health_check():
    """Health check for monitoring."""
    return Response('{"status": "ok", "service": "coach-copilot"}', media_type="application/json")


def run():
    app_logger.info("Reading the knowledge files")
    try:
        index_base_knowledge()
    except Exception as e:
        app_logger.warning(f"The knowledge files are not searchable: {e}")
    ui.run(
        title="Coach Copilot",
        host=settings.host,
        port=settings.port,
        reload=False,
        show=settings.host == "127.0.0.1",
        storage_secret=storage_secret(),
    )


if __name__ == "__main__":
    run()
