"""Tests for the optional LLM engine and the fallback to rules.

No test here touches the internet. Instead we use a FakeClient that pretends
to be the OpenAI client and returns whatever reply we choose.
"""

from types import SimpleNamespace

import pytest

from memorymesh import db, llm
from memorymesh.engine import add_fact
from memorymesh.llm import LLMError, decide, parse_reply
from memorymesh.models import ACTIVE, ADD, REPLACE, Decision, Fact, Memory


class FakeClient:
    """Looks like OpenAI() just enough for llm.ask(): client.chat.completions.create()."""

    def __init__(self, reply="", error=None):
        self.reply = reply
        self.error = error
        self.calls = []  # every request we received, so tests can inspect them
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        message = SimpleNamespace(content=self.reply)
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])


def make_memory(memory_id=1, value="Delhi", valid_from="2025-01-01"):
    """An existing active memory about where Richal lives."""
    return Memory(
        id=memory_id, subject="Richal", attribute="lives_in", value=value, text="",
        context="general", source="user", confidence=0.9, valid_from=valid_from,
        valid_to=None, created_at="2025-01-01T00:00:00", status=ACTIVE,
    )


NEW_FACT = Fact("Richal", "lives_in", "Pune", valid_from="2026-03-01")
GOOD_REPLY = '{"action": "REPLACE", "related_memory_id": 1, "reason": "Moved to Pune."}'


# --- decide() with a fake client ---------------------------------------------

def test_valid_reply_becomes_llm_decision():
    client = FakeClient(GOOD_REPLY)
    decision = decide(NEW_FACT, [make_memory()], client=client)

    assert decision == Decision(REPLACE, "Moved to Pune.", 1, engine="llm")
    # The prompt sent to the model mentions both values.
    prompt = client.calls[0]["messages"][1]["content"]
    assert "Pune" in prompt and "Delhi" in prompt


def test_reply_wrapped_in_code_fence_is_accepted():
    reply = "Here you go:\n```json\n" + GOOD_REPLY + "\n```"
    assert parse_reply(reply, NEW_FACT, [make_memory()]).action == REPLACE


def test_lowercase_action_is_accepted():
    reply = '{"action": "coexist", "related_memory_id": "1", "reason": "Both true."}'
    assert parse_reply(reply, NEW_FACT, [make_memory()]).action == "COEXIST"


@pytest.mark.parametrize(
    "bad_reply",
    [
        "I think it should be replaced.",                                   # no JSON
        '{"action": "REPLACE", "related_memory_id": 1, "reason": ',         # broken JSON
        '{"action": "DELETE", "related_memory_id": 1, "reason": "x"}',      # unknown action
        '{"action": "ADD", "related_memory_id": 1, "reason": "x"}',         # ADD not allowed
        '{"action": "REPLACE", "related_memory_id": 99, "reason": "x"}',    # made-up id
        '{"action": "REPLACE", "related_memory_id": null, "reason": "x"}',  # missing id
        '{"action": "REPLACE", "related_memory_id": 1, "reason": ""}',      # no reason
        '["REPLACE", 1]',                                                   # not an object
    ],
)
def test_unusable_replies_raise(bad_reply):
    with pytest.raises(LLMError):
        parse_reply(bad_reply, NEW_FACT, [make_memory()])


def test_replace_with_older_fact_is_refused():
    old_fact = Fact("Richal", "lives_in", "Mumbai", valid_from="2020-01-01")
    with pytest.raises(LLMError, match="timeline"):
        parse_reply(GOOD_REPLY, old_fact, [make_memory()])


def test_no_existing_memories_means_no_api_call():
    client = FakeClient(GOOD_REPLY)
    with pytest.raises(LLMError):
        decide(NEW_FACT, [], client=client)
    assert client.calls == []


def test_make_client_without_key_raises():
    with pytest.raises(LLMError):
        llm.make_client()


def test_check_connection_returns_reply():
    assert llm.check_connection(client=FakeClient("  OK \n")) == "OK"


# --- engine: LLM first, rules as fallback --------------------------------------

@pytest.fixture
def conn():
    """A fresh in-memory database with Delhi already stored."""
    connection = db.connect(":memory:")
    add_fact(connection, Fact("Richal", "lives_in", "Delhi", valid_from="2025-01-01"))
    yield connection
    connection.close()


def test_engine_uses_llm_decision(conn, monkeypatch):
    monkeypatch.setattr(
        llm, "decide",
        lambda fact, existing: Decision(REPLACE, "LLM says moved.", existing[0].id, "llm"),
    )
    result = add_fact(conn, NEW_FACT, use_llm=True)

    assert result.decision.engine == "llm"
    assert db.list_conflicts(conn)[0].engine == "llm"


def test_engine_falls_back_to_rules_when_llm_fails(conn, monkeypatch):
    def broken_llm(fact, existing):
        raise TimeoutError("request timed out")

    monkeypatch.setattr(llm, "decide", broken_llm)
    result = add_fact(conn, NEW_FACT, use_llm=True)

    assert result.decision.action == REPLACE        # the rules' answer
    assert result.decision.engine == "rules"
    assert "LLM unavailable" in result.decision.reason
    assert "timed out" in result.decision.reason


def test_engine_skips_llm_for_add(monkeypatch):
    def must_not_be_called(fact, existing):
        raise AssertionError("LLM should not be asked about a brand-new fact")

    monkeypatch.setattr(llm, "decide", must_not_be_called)
    connection = db.connect(":memory:")
    result = add_fact(connection, NEW_FACT, use_llm=True)
    connection.close()
    assert result.decision.action == ADD


def test_engine_uses_rules_by_default_without_key(conn, monkeypatch):
    # conftest.py clears LLM_API_KEY, so use_llm=None means "rules".
    monkeypatch.setattr(llm, "decide", lambda f, e: pytest.fail("LLM was called"))
    assert add_fact(conn, NEW_FACT).decision.engine == "rules"


def test_real_client_falls_back_when_server_unreachable(conn, monkeypatch):
    # A real OpenAI client pointed at a closed port on this computer: the
    # request fails fast, and the engine must quietly use the rules.
    monkeypatch.setenv("LLM_API_KEY", "fake-key-for-testing")
    monkeypatch.setenv("LLM_BASE_URL", "http://127.0.0.1:9/v1")
    result = add_fact(conn, NEW_FACT)  # use_llm=None -> key is set -> try LLM

    assert result.decision.engine == "rules"
    assert "LLM unavailable" in result.decision.reason


def test_ai_can_be_kept_out_of_conflict_judging(conn, monkeypatch):
    # The online server sets LLM_JUDGES_CONFLICTS=false: the AI only reads
    # sentences there, and the rules judge every conflict.
    monkeypatch.setenv("LLM_JUDGES_CONFLICTS", "false")
    monkeypatch.setattr(llm, "decide", lambda f, e: pytest.fail("the AI must not judge"))
    result = add_fact(conn, NEW_FACT, use_llm=True)
    assert result.decision.action == REPLACE and result.decision.engine == "rules"
    assert "LLM unavailable" not in result.decision.reason
