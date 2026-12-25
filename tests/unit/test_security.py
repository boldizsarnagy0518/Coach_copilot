"""Safe defaults: local address, generated secret, limited PIN attempts."""

import re
from pathlib import Path
from types import SimpleNamespace

import pytest

import src.app as ui_app
from src.config import Settings, settings

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def started_with(monkeypatch, tmp_path):
    """Arguments that run() gives to the web server."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(ui_app, "index_base_knowledge", lambda: 0)

    def start():
        seen = {}
        monkeypatch.setattr(ui_app.ui, "run", lambda *_, **kwargs: seen.update(kwargs))
        ui_app.run()
        return seen

    return start


def test_app_listens_on_this_computer_only(started_with):
    assert started_with().get("host") == "127.0.0.1"


def test_storage_secret_is_random_and_kept(started_with, tmp_path):
    first = started_with()["storage_secret"]
    assert first != "coach_copilot_secret" and len(first) >= 32
    assert started_with()["storage_secret"] == first, "a restart must not log everybody out"
    (tmp_path / ".nicegui" / "storage_secret").unlink()
    assert started_with()["storage_secret"] != first


def test_generated_secret_is_ignored_by_git():
    assert ".nicegui/" in (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()


def test_no_secret_in_the_source():
    for path in (ROOT / "src").rglob("*.py"):
        assert not re.search(r'storage_secret\s*=\s*["\']', path.read_text(encoding="utf-8")), path


@pytest.fixture
def guard(monkeypatch):
    from src.auth import LoginGuard

    monkeypatch.setattr(settings, "athlete_pins", '{"Anna Example": "4711", "No Pin": ""}')
    clock = SimpleNamespace(now=0.0)
    return LoginGuard(clock=lambda: clock.now), clock


def test_right_pin_opens_and_wrong_pin_does_not(guard):
    login, _ = guard
    assert login.try_pin("Anna Example", "0000") != ""
    assert login.try_pin("Anna Example", "4711") == ""


def test_attempts_are_limited_even_with_the_right_pin(guard):
    login, clock = guard
    for _ in range(5):
        assert login.try_pin("Anna Example", "0000")
    assert "Too many" in login.try_pin("Anna Example", "4711")
    clock.now = 15 * 60 + 1
    assert login.try_pin("Anna Example", "4711") == ""


def test_success_resets_the_counter(guard):
    login, _ = guard
    for _ in range(3):
        for _ in range(4):
            login.try_pin("Anna Example", "0000")
        assert login.try_pin("Anna Example", "4711") == ""


@pytest.mark.parametrize("name,pin", [("No Pin", ""), ("Nobody", ""), ("Nobody", "None"), ("", ""), (None, None)])
def test_no_login_without_a_configured_pin(guard, name, pin):
    login, _ = guard
    assert login.try_pin(name, pin) != ""


def test_unknown_names_do_not_fill_the_memory(guard):
    login, _ = guard
    for i in range(50):
        login.try_pin(f"Nobody {i}", "x")
    assert len(login.failures) == 0


def test_model_text_cannot_add_html():
    shown = ui_app.safe_markdown('**ok** <img src=x onerror="alert(1)"> [x](javascript:alert(1)) 3 < 5')
    assert "<img" not in shown and "javascript:" not in shown and "**ok**" in shown


def test_example_settings_are_valid_and_hold_no_secret():
    text = (ROOT / ".env.example").read_text(encoding="utf-8")
    example = Settings(_env_file=ROOT / ".env.example")
    assert example.host == "127.0.0.1"
    assert not re.search(r"^LANGFUSE", text, re.M), "tracing must be off by default"


def test_the_vector_store_sends_no_usage_data():
    from src.rag import create_chat_vectorstore

    store = create_chat_vectorstore("telemetry-test")
    assert store._client.get_settings().anonymized_telemetry is False
