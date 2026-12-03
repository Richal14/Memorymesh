"""The AI reader: any sentence -> checked facts. A fake AI stands in for Groq/Gemini,
so these tests need no internet and no key."""

import json
from datetime import date

import pytest

from memorymesh import db, llm, service
from memorymesh.parser import ParseError, extract_with_llm, grounded
from tests.test_llm import FakeClient

TODAY = date(2026, 12, 2)


def reply(*facts):
    """What a well-behaved AI would answer."""
    return json.dumps({"facts": list(facts)})


def fact(subject, attribute, value, valid_from=None, context="general"):
    return {"subject": subject, "attribute": attribute, "value": value,
            "context": context, "valid_from": valid_from}


# --- extract_with_llm -----------------------------------------------------------------
def test_one_sentence_can_hold_several_facts():
    client = FakeClient(reply(fact("Riya", "description", "kind"), fact("Riya", "lives_in", "Pune")))
    facts = extract_with_llm("Riya is kind and lives in Pune", "Richal", TODAY, client)
    assert [(f.subject, f.attribute, f.value) for f in facts] == [
        ("Riya", "description", "kind"), ("Riya", "lives_in", "Pune")]


def test_the_prompt_knows_who_is_speaking_and_today():
    client = FakeClient(reply(fact("Richal", "likes", "chess")))
    extract_with_llm("I like chess", "Richal", TODAY, client)
    system = client.calls[0]["messages"][0]["content"]
    assert "Richal" in system and "2026-12-02" in system


def test_i_and_me_become_the_speakers_name():
    client = FakeClient(reply(fact("I", "likes", "chess")))
    [f] = extract_with_llm("I like chess", "Richal", TODAY, client)
    assert f.subject == "Richal"


def test_dates_are_kept_and_bad_dates_dropped():
    client = FakeClient(reply(fact("Richal", "lives_in", "Pune", "2026-11-25"),
                              fact("Richal", "works_at", "TCS", "last week")))
    first, second = extract_with_llm("I moved to Pune last week and work at TCS", "Richal", TODAY, client)
    assert first.valid_from == "2026-11-25" and second.valid_from is None


def test_invented_values_are_dropped():
    # "never store blindly": the AI may only repeat words that were typed
    client = FakeClient(reply(fact("Riya", "description", "kind"), fact("Riya", "works_at", "a hospital")))
    facts = extract_with_llm("Riya is kind", "Richal", TODAY, client)
    assert [f.value for f in facts] == ["kind"]


def test_invented_people_are_dropped():
    client = FakeClient(reply(fact("Priya", "description", "kind")))
    with pytest.raises(ParseError):
        extract_with_llm("Riya is kind", "Richal", TODAY, client)


@pytest.mark.parametrize("bad_reply", [
    "Sure! Riya is kind.",                       # no JSON
    '{"facts": "Riya is kind"}',                 # not a list
    '{"facts": []}',                             # unsure: nothing found
    '{"facts": [{"subject": "Riya"}]}',          # missing parts
    reply(fact("Riya", "Has Spaces!", "kind")),  # broken attribute name
])
def test_broken_or_unsure_replies_raise(bad_reply):
    with pytest.raises(ParseError):
        extract_with_llm("Riya is kind", "Richal", TODAY, FakeClient(bad_reply))


def test_grounded():
    assert grounded("good girl", "riya is a good girl")
    assert grounded("cars", "Riya likes her car")      # plural / singular
    assert not grounded("nurse", "Riya is kind")


# --- The chat flow with an AI key ------------------------------------------------------
@pytest.fixture
def conn():
    return db.connect(":memory:")


def use_fake_ai(monkeypatch, client):
    monkeypatch.setattr(llm, "make_client", lambda: client)


def test_chat_asks_the_ai_when_the_patterns_cannot_read_it(conn, monkeypatch):
    use_fake_ai(monkeypatch, FakeClient(reply(fact("Riya", "description", "kind"),
                                              fact("Riya", "lives_in", "Pune"))))
    results = service.chat(conn, "Riya is kind and lives in Pune", use_llm=True)["results"]
    assert [(r["understood_by"], r["memory"]["attribute"], r["memory"]["value"]) for r in results] == [
        ("ai", "description", "kind"), ("ai", "lives_in", "Pune")]
    assert results[0]["read_by"] == "Read by AI"
    assert results[0]["card"]["title"] == "New: Riya is kind."


def test_every_ai_fact_still_goes_through_the_conflict_engine(conn, monkeypatch):
    use_fake_ai(monkeypatch, FakeClient(reply(fact("Riya", "lives_in", "Delhi", "2025-01-01"))))
    service.chat(conn, "Riya lives in Delhi since 2025", use_llm=True)
    use_fake_ai(monkeypatch, FakeClient(reply(fact("Riya", "lives_in", "Pune", "2026-03-01"))))
    [result] = service.chat(conn, "Riya moved to Pune in March 2026", use_llm=True)["results"]
    # The AI only READ the sentence; the decision is still made by the engine.
    assert result["decision"]["action"] in {"REPLACE", "COEXIST", "REJECT", "MODIFY"}
    assert result["card"]["title"].startswith("Updated")


def test_ai_down_falls_back_to_the_patterns(conn, monkeypatch):
    use_fake_ai(monkeypatch, FakeClient(error=RuntimeError("rate limited")))
    [result] = service.chat(conn, "I live in Pune", use_llm=True)["results"]
    assert result["understood_by"] == "rules"


def test_ai_unsure_and_no_pattern_means_a_note(conn, monkeypatch):
    use_fake_ai(monkeypatch, FakeClient('{"facts": []}'))
    [result] = service.chat(conn, "The sky looks strange today", use_llm=True)["results"]
    assert result["understood_by"] == "note"


def test_ai_that_invents_everything_is_not_trusted(conn, monkeypatch):
    use_fake_ai(monkeypatch, FakeClient(reply(fact("Riya", "works_at", "Google"))))
    [result] = service.chat(conn, "riya is a good girl", use_llm=True)["results"]
    assert result["understood_by"] == "note"  # nothing invented was stored
    assert result["memory"]["value"] == "riya is a good girl"


def test_without_a_key_nothing_calls_the_ai(conn, monkeypatch):
    def no_ai():
        raise AssertionError("the AI must not be called without use_llm")
    monkeypatch.setattr(llm, "make_client", no_ai)
    assert service.chat(conn, "riya is a good girl")["results"][0]["understood_by"] == "note"


# --- Fixes found while testing with the real AI (Gemini) ----------------------------
def test_missing_dates_come_from_the_right_part_of_the_sentence():
    # The real AI left "last week" out; the built-in date reader fills it in,
    # and only for the fact whose part of the sentence mentions it.
    client = FakeClient(reply(fact("Richal", "lives_in", "Mumbai"), fact("Richal", "works_at", "Infosys")))
    mumbai, infosys = extract_with_llm("I moved to Mumbai last week and I work at Infosys", "Richal", TODAY, client)
    assert mumbai.valid_from == "2026-11-25" and infosys.valid_from is None


def test_names_are_capitalised():
    [f] = extract_with_llm("riya is kind", "Richal", TODAY, FakeClient(reply(fact("riya", "description", "kind"))))
    assert f.subject == "Riya"


def test_verbs_as_attributes_read_naturally():
    from memorymesh import phrasing
    from memorymesh.models import Fact
    plays = Fact("Asha", "plays", "the violin")
    assert phrasing.sentence(plays) == "Asha plays the violin"
    assert phrasing.topic_title("Asha", "plays") == "What Asha plays"
    # words that only LOOK like verbs keep the old wording
    assert phrasing.sentence(Fact("Server A", "status", "up")) == "Server A's status is up"


def test_health_shows_why_the_ai_reader_failed_without_the_key(conn, monkeypatch):
    # The owner can see what the AI service rejected (GET /health), but the key
    # itself is scrubbed even if an error message happens to contain it.
    monkeypatch.setenv("LLM_API_KEY", "AIzaTEST-SECRET-123")
    use_fake_ai(monkeypatch, FakeClient(error=RuntimeError("rejected key AIzaTEST-SECRET-123")))
    service.chat(conn, "Riya is kind", use_llm=True)
    error = service.LAST_AI_ERROR
    assert error["type"] == "RuntimeError"
    assert "AIzaTEST-SECRET-123" not in str(error) and "[key hidden]" in error["message"]


# --- Speed: patterns first, the AI only when needed, and never for long ---------------
def test_sentences_the_patterns_know_never_wait_for_the_ai(conn, monkeypatch):
    def must_not_be_called():
        raise AssertionError("the AI was asked although the patterns understood it")
    monkeypatch.setattr(llm, "make_client", must_not_be_called)
    [result] = service.chat(conn, "I live in Pune", use_llm=True)["results"]
    assert result["understood_by"] == "rules"


def test_a_slow_ai_is_given_up_on_quickly(conn, monkeypatch):
    import time

    class SlowClient:
        """An AI that would take 10 s to answer."""
        class chat:
            class completions:
                @staticmethod
                def create(**kwargs):
                    time.sleep(10)

    monkeypatch.setattr(llm, "make_client", lambda: SlowClient())
    monkeypatch.setattr("memorymesh.config.AI_READ_SECONDS", 0.3)
    start = time.time()
    [result] = service.chat(conn, "The sky looks strange today", use_llm=True)["results"]
    assert time.time() - start < 2  # not 10 s
    assert result["understood_by"] == "note"
    assert "longer than" in service.LAST_AI_ERROR["message"]


def test_cloudflare_runs_the_ai_when_set_up(monkeypatch):
    from memorymesh import config
    monkeypatch.setenv("LLM_API_KEY", "sk-or-something")
    assert config.llm_service() == "openai-compatible"
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "acct123")
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "cf-token")
    assert config.llm_service() == "cloudflare"
    assert config.llm_api_key() == "cf-token"
    assert config.llm_base_url() == "https://api.cloudflare.com/client/v4/accounts/acct123/ai/v1"
    assert config.llm_model() == "@cf/meta/llama-3.3-70b-instruct-fp8-fast"
    monkeypatch.setenv("LLM_USE_CLOUDFLARE", "false")
    assert config.llm_service() == "openai-compatible"
