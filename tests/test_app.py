"""Tests for the Streamlit app, using Streamlit's built-in AppTest.

AppTest runs app.py without a browser and lets us type and click from code.
Each test points the app at its own temporary database.
"""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from memorymesh.demo import DEMO_FACTS

APP_PATH = str(Path(__file__).parent.parent / "app.py")


def start_app(tmp_path, monkeypatch, **env) -> AppTest:
    """Run the app against a fresh database in a temporary folder."""
    monkeypatch.setenv("MEMORYMESH_DB_PATH", str(tmp_path / "test.db"))
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    at = AppTest.from_file(APP_PATH, default_timeout=60)
    at.run()
    assert not at.exception
    return at


@pytest.fixture
def app(tmp_path, monkeypatch):
    """The app with no AI key (conftest.py already blanks LLM_API_KEY)."""
    return start_app(tmp_path, monkeypatch)


def click(at, label: str) -> None:
    """Click the button with this label, then rerun the app."""
    next(b for b in at.button if b.label == label).click().run()
    assert not at.exception


def tell(at, sentence: str, who: str = "Me") -> None:
    """Type a sentence, choose who said it, press Remember."""
    at.text_area(key="sentence").input(sentence)
    at.selectbox(key="who").select(who)
    click(at, "Remember")


def metric(at, label: str) -> str:
    """The value of the number at the top with this label."""
    return next(m.value for m in at.metric if m.label == label)


def page_html(at) -> str:
    """All markdown on the page joined together, to search for text."""
    return "\n".join(m.value for m in at.markdown)


def test_starts_empty_with_plain_labels(app):
    assert [m.label for m in app.metric] == ["Remembered", "Updated", "Ignored", "Decisions"]
    assert metric(app, "Remembered") == "0"
    assert not app.tabs  # no tabs at the top any more


def test_sentence_to_result_card(app):
    tell(app, "I live in Bangalore since 2024")
    assert "New: Richal lives in Bangalore." in page_html(app)
    assert app.text_area(key="sentence").value == ""  # box is cleared

    tell(app, "I moved to Pune in March 2026")
    html = page_html(app)
    assert "Updated: Richal now lives in Pune." in html
    assert "“Bangalore” is moved to history." in html
    assert "Where Richal lives" in html
    assert "lives_in" not in html  # no jargon on screen
    assert metric(app, "Updated") == "1"


def test_unknown_source_is_ignored_with_reason(app):
    tell(app, "I live in Pune")
    tell(app, "Richal lives in Chennai", who="Unknown")
    html = page_html(app)
    assert "Ignored: Richal lives in Chennai." in html
    assert "an unknown source is less reliable than you" in html.lower()
    assert metric(app, "Ignored") == "1"


def test_not_understood_shows_friendly_error(app):
    tell(app, "Hello there")
    assert "didn't understand" in app.error[0].value
    assert metric(app, "Remembered") == "0"


def test_advanced_fields_override(app):
    app.text_input(key="adv_subject").input("Server A")
    app.text_input(key="adv_attribute").input("python version")
    app.text_input(key="adv_value").input("3.12")
    click(app, "Remember")
    assert "New: Server A's python version is 3.12." in page_html(app)


def test_ask_answers_in_a_bubble(app):
    tell(app, "I live in Pune")
    app.chat_input(key="question").set_value("Where do I live?").run()
    assert not app.exception
    assert "Richal lives in Pune." in page_html(app)
    assert any("Based on: you" in c.value for c in app.caption)


def test_demo_one_fact_at_a_time_then_exit(app):
    tell(app, "I live in Bangalore")             # my own memory, must survive the demo

    click(app, "▶ Play demo")
    assert metric(app, "Remembered") == "0"      # demo has its own memory
    click(app, "Next fact ▶")
    assert "New: Richal lives in Delhi." in page_html(app)
    click(app, "Next fact ▶")
    assert "Updated: Richal now lives in Pune." in page_html(app)
    for _ in range(len(DEMO_FACTS) - 2):
        click(app, "Next fact ▶")
    assert "Demo complete" in page_html(app)
    assert metric(app, "Decisions") == "8"

    click(app, "Exit demo")
    assert metric(app, "Remembered") == "1"      # back to my own memory
    assert "Bangalore" in page_html(app)


def test_erase_all_memories(app):
    tell(app, "I live in Pune")
    app.checkbox(key="confirm_reset").check().run()
    click(app, "Erase all memories")
    assert metric(app, "Remembered") == "0"


def test_ai_switch_and_fallback(tmp_path, monkeypatch):
    # A key is "set" but the server is a closed local port: every AI call
    # fails, and the app must quietly use the built-in rules.
    app = start_app(tmp_path, monkeypatch,
                    LLM_API_KEY="fake-key-for-testing", LLM_BASE_URL="http://127.0.0.1:9/v1")
    assert app.toggle(key="use_llm").value is True
    tell(app, "I live in Delhi")
    tell(app, "I moved to Pune")
    assert "Updated: Richal now lives in Pune." in page_html(app)
    assert any("AI was unavailable" in c.value for c in app.caption)

    click(app, "Test AI connection")
    assert any("AI test failed" in err.value for err in app.error)
