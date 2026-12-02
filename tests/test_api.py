"""Tests for the FastAPI backend (api.py).

TestClient calls the API directly in Python, with no server and no network.
Each test gets its own temporary database folder.
"""

import pytest
from fastapi.testclient import TestClient

from api import create_app
from memorymesh.demo import DEMO_FACTS


@pytest.fixture
def client(tmp_path):
    """An API client backed by a fresh temporary database."""
    with TestClient(create_app(str(tmp_path / "test.db"))) as test_client:
        yield test_client


def tell(client, sentence, source="me", space="main", **extra):
    """POST /facts and return the JSON reply (checking it succeeded)."""
    response = client.post(f"/facts?space={space}",
                            json={"sentence": sentence, "source": source, **extra})
    assert response.status_code == 201, response.text
    return response.json()


# --- POST /facts ----------------------------------------------------------------

def test_post_fact_new_then_updated(client):
    first = tell(client, "I live in Bangalore since 2024")
    assert first["decision"]["action"] == "ADD"
    assert first["card"] == {
        "colour": "green", "icon": "✨", "title": "New: Richal lives in Bangalore.",
        "detail": "This is the first thing I know about this.",
    }
    assert first["memory"]["valid_from"] == "2024-01-01"

    second = tell(client, "I moved to Pune in March 2026")
    assert second["decision"]["action"] == "REPLACE"
    assert second["decision"]["engine"] == "rules"
    assert second["card"]["title"] == "Updated: Richal now lives in Pune."
    assert second["card"]["detail"] == "“Bangalore” is moved to history."
    topic = second["topic"]
    assert topic["title"] == "Where Richal lives"
    assert topic["current"] == ["Pune"]
    assert [line["state"] for line in topic["lines"]] == ["old", "current"]
    assert topic["story"] == ("Richal lives in Pune (since Mar 2026). "
                              "Earlier: Bangalore (Jan 2024 – Mar 2026).")


def test_post_fact_unknown_source_is_ignored(client):
    tell(client, "I live in Pune")
    reply = tell(client, "Richal lives in Chennai", source="unknown")
    assert reply["decision"]["action"] == "REJECT"
    assert reply["card"]["colour"] == "red"
    assert "an unknown source is less reliable than you" in reply["card"]["detail"].lower()
    assert reply["memory"]["status"] == "rejected"
    assert reply["memory"]["who"] == "an unknown source"


def test_post_fact_with_overrides_and_name(client):
    reply = tell(client, "", subject="Server A", attribute="python version", value="3.12",
                 valid_from="2026-01-15", confidence=0.95)
    assert reply["card"]["title"] == "New: Server A's python version is 3.12."
    assert reply["memory"]["confidence"] == 0.95
    assert reply["memory"]["valid_from"] == "2026-01-15"

    reply = tell(client, "I live in Goa", name="Asha")
    assert reply["memory"]["subject"] == "Asha"


def test_post_fact_not_understood_gives_friendly_422(client):
    response = client.post("/facts", json={"sentence": "Hello there"})
    assert response.status_code == 422
    assert "didn't understand" in response.json()["detail"]


@pytest.mark.parametrize(
    "body",
    [
        {"sentence": "I live in Pune", "source": "my cat"},   # unknown source
        {"sentence": "I live in Pune", "confidence": 2},      # confidence above 1
        {"sentence": "I live in Pune", "valid_from": "soon"},  # not a date
    ],
)
def test_post_fact_rejects_bad_input(client, body):
    assert client.post("/facts", json=body).status_code == 422


def test_post_fact_gives_ids_for_animation(client):
    first = tell(client, "I live in Pune")
    dup = tell(client, "I live in Pune")
    assert dup["card"]["colour"] == "grey"
    assert dup["decision"]["related_memory_id"] == first["memory"]["id"]

    lines = {line["id"]: line for line in dup["topic"]["lines"]}
    original, repeat = lines[first["memory"]["id"]], lines[dup["memory"]["id"]]
    assert original["confirmations"] == 1          # confidence bar can grow
    assert original["who"] == "you"
    assert repeat["duplicate"] is True
    assert repeat["related_id"] == first["memory"]["id"]

    rumour = tell(client, "Richal lives in Mumbai", source="unknown")
    rumour_line = next(l for l in rumour["topic"]["lines"] if l["id"] == rumour["memory"]["id"])
    assert (rumour_line["state"], rumour_line["duplicate"]) == ("rejected", False)


# --- GET /topics ---------------------------------------------------------------

def test_get_topics_newest_first_as_stories(client):
    assert client.get("/topics").json() == []
    tell(client, "I live in Delhi since 2024")
    tell(client, "I drink tea at home")
    tell(client, "I drink coffee at work")

    topics = client.get("/topics").json()
    assert [t["title"] for t in topics] == ["What Richal drinks", "Where Richal lives"]
    assert topics[0]["story"].startswith("Richal drinks tea at home (since")
    assert topics[0]["current"] == ["tea at home", "coffee at work"]


# --- POST /ask -------------------------------------------------------------------

def test_post_ask(client):
    tell(client, "I live in Delhi since 2024")
    tell(client, "I moved to Pune in March 2026")
    reply = client.post("/ask", json={"question": "Where do I live?"}).json()
    assert reply["answer"] == "Richal lives in Pune. Before that: Delhi (until Mar 2026)."
    assert reply["engine"] == "rules"
    assert reply["based_on_text"] == "Based on: you, Mar 2026 · you, Jan 2024"
    assert [b["value"] for b in reply["based_on"]] == ["Pune", "Delhi"]


def test_post_ask_requires_a_question(client):
    assert client.post("/ask", json={}).status_code == 422


# --- GET /stats ------------------------------------------------------------------

def test_get_stats(client):
    assert client.get("/stats").json() == {
        "remembered": 0, "updated": 0, "ignored": 0, "decisions": 0, "topics": 0,
    }
    tell(client, "I live in Delhi since 2024")
    tell(client, "I moved to Pune in March 2026")
    tell(client, "I live in Pune")              # duplicate -> ignored
    assert client.get("/stats").json() == {
        "remembered": 1, "updated": 1, "ignored": 1, "decisions": 2, "topics": 1,
    }


# --- GET /graph --------------------------------------------------------------------

def test_get_graph(client):
    tell(client, "I live in Delhi since 2024")
    tell(client, "I moved to Pune in March 2026")
    graph = client.get("/graph").json()
    assert [(n["label"], n["colour"]) for n in graph["nodes"]] == [("Delhi", "grey"), ("Pune", "green")]
    assert graph["nodes"][0]["topic"] == "Where Richal lives"
    [link] = graph["links"]
    delhi, pune = graph["nodes"]
    assert (link["source"], link["target"]) == (pune["id"], delhi["id"])
    assert (link["action"], link["label"]) == ("REPLACE", "replaced")


# --- POST /demo/next -------------------------------------------------------------

def test_demo_next_steps_through_the_story(client):
    tell(client, "I live in Bangalore since 2024")  # my own memory

    first = client.post("/demo/next").json()
    total = len(DEMO_FACTS)
    assert (first["step"], first["total"], first["done"]) == (1, total, False)
    assert first["fact_text"] == "I live in Delhi"
    assert first["said_by"] == "you"
    assert first["result"]["card"]["title"] == "New: Richal lives in Delhi."
    assert first["next_fact"] == "I moved to Pune in March 2026"

    second = client.post("/demo/next").json()
    assert second["result"]["card"]["title"] == "Updated: Richal now lives in Pune."

    for _ in range(total - 2):
        last = client.post("/demo/next").json()
    assert (last["step"], last["done"], last["next_fact"]) == (total, True, None)
    # The last fact upgrades Server A, which breaks Library X: a warning.
    assert last["result"]["warnings"][0]["message"].startswith("⚠️ Library X may break")

    # Calling again after the end changes nothing.
    extra = client.post("/demo/next").json()
    assert (extra["step"], extra["done"], extra["result"]) == (total, True, None)

    # The demo has its own memory; mine is untouched.
    assert client.get("/stats?space=demo").json()["decisions"] == 8
    assert client.get("/stats").json()["remembered"] == 1


# --- POST /reset --------------------------------------------------------------------

def test_reset_main_only(client):
    tell(client, "I live in Pune")
    client.post("/demo/next")

    reply = client.post("/reset").json()
    assert reply == {"space": "main", "erased": 1}
    assert client.get("/stats").json()["remembered"] == 0
    assert client.get("/stats?space=demo").json()["remembered"] == 1  # demo untouched


def test_reset_demo_restarts_the_demo(client):
    client.post("/demo/next")
    client.post("/demo/next")
    assert client.post("/reset?space=demo").json() == {"space": "demo", "erased": 2}
    assert client.post("/demo/next").json()["step"] == 1


def test_unknown_space_is_rejected(client):
    assert client.get("/stats?space=other").status_code == 422


# --- AI key set but unreachable: still works --------------------------------------

def test_llm_fallback_through_the_api(client, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "fake-key-for-testing")
    monkeypatch.setenv("LLM_BASE_URL", "http://127.0.0.1:9/v1")  # closed local port
    tell(client, "I live in Delhi")
    reply = tell(client, "I moved to Pune")
    assert reply["decision"]["action"] == "REPLACE"
    assert reply["decision"]["engine"] == "rules"
    assert reply["decision"]["llm_fallback"] is True

    # use_llm=false skips the AI entirely.
    quiet = tell(client, "I live in Goa", use_llm=False)
    assert quiet["decision"]["llm_fallback"] is False


def test_docs_page_is_available(client):
    assert client.get("/docs").status_code == 200
    assert "/facts" in client.get("/openapi.json").json()["paths"]


# --- GET /demo and story captions --------------------------------------------------

def test_demo_status_previews_without_adding(client):
    status = client.get("/demo").json()
    assert (status["step"], status["total"], status["done"]) == (0, len(DEMO_FACTS), False)
    assert status["next_fact"] == "I live in Delhi"
    assert status["next_caption"].startswith("Meet Richal")
    assert status["result"] is None
    assert client.get("/demo").json()["step"] == 0  # looking changes nothing


def test_demo_next_includes_story_captions(client):
    first = client.post("/demo/next").json()
    assert first["caption"].startswith("Meet Richal")
    assert first["next_caption"] == "Richal moves cities… watch the memory update"
    assert client.get("/demo").json()["step"] == 1

    for _ in range(len(DEMO_FACTS) - 1):
        last = client.post("/demo/next").json()
    assert last["done"] is True
    assert (last["next_fact"], last["next_caption"]) == (None, None)
    assert client.get("/demo").json()["done"] is True


# --- Dependencies through the API (Phase A) ------------------------------------------------

def server_story(client):
    """Server A runs 3.11, Library X needs it, then Server A is upgraded."""
    tell(client, "Server A runs Python 3.11 since 2025")
    library = tell(client, "Library X needs Python 3.11 on Server A")
    upgrade = tell(client, "Server A migrated to Python 3.12")
    return library, upgrade


def test_upgrade_returns_dependency_warning(client):
    library, upgrade = server_story(client)
    assert library["warnings"] == []
    assert upgrade["decision"]["action"] == "REPLACE"
    assert upgrade["warnings"] == [{
        "memory_id": library["memory"]["id"],
        "message": "⚠️ Library X may break on Server A after the upgrade to Python 3.12 "
                   "(it needs Python 3.11).",
    }]


def test_topic_lines_show_needs_review(client):
    library, _ = server_story(client)
    topic = next(t for t in client.get("/topics").json() if t["title"] == "What Library X needs")
    [line] = topic["lines"]
    assert line["id"] == library["memory"]["id"]
    assert line["depends_on"] == "what Server A runs"
    assert line["needs_review"] is True
    assert line["review"].startswith("⚠️ Library X may break")


def test_graph_has_dashed_dependency_link(client):
    library, upgrade = server_story(client)
    links = client.get("/graph").json()["links"]
    [dependency] = [l for l in links if l["kind"] == "dependency"]
    assert dependency == {
        "source": library["memory"]["id"],
        "target": upgrade["memory"]["id"],   # always points at the CURRENT value
        "action": "DEPENDS",
        "label": "needs review",
        "kind": "dependency",
        "broken": True,
    }


def test_reviews_list_and_resolve(client):
    library, _ = server_story(client)
    [review] = client.get("/reviews").json()
    assert review["memory_id"] == library["memory"]["id"]
    assert review["fact"] == "Library X needs Python 3.11"

    assert client.post(f"/reviews/{review['id']}/resolve").json() == {"resolved": True}
    assert client.get("/reviews").json() == []
    assert client.post(f"/reviews/{review['id']}/resolve").status_code == 404
    line = next(t for t in client.get("/topics").json()
                if t["title"] == "What Library X needs")["lines"][0]
    assert line["needs_review"] is False


def test_negation_gets_a_friendly_explanation(client):
    response = client.post("/facts", json={"sentence": "I don't drink coffee anymore"})
    assert response.status_code == 422
    assert "only remember what's true" in response.json()["detail"]


def test_ask_uses_time_and_context(client):
    tell(client, "I live in Delhi since 2024")
    tell(client, "I moved to Pune in March 2026")
    tell(client, "I drink tea at home")
    tell(client, "I drink coffee at work")
    ask_ = lambda q: client.post("/ask", json={"question": q}).json()["answer"]  # noqa: E731
    assert ask_("Where did I live in 2025?") == "In 2025: Richal lived in Delhi."
    assert ask_("What do I drink at work?") == "Richal drinks coffee at work."


# --- Private memory per visitor (Phase B) --------------------------------------------------

ALICE = {"X-Visitor-Id": "alice-1234-abcd"}
BOB = {"X-Visitor-Id": "bob-5678-efgh"}


def post_as(client, headers, sentence, source="me"):
    """POST /facts as one visitor."""
    response = client.post("/facts", json={"sentence": sentence, "source": source},
                           headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def test_visitors_have_private_memories(client):
    post_as(client, ALICE, "I live in Delhi since 2024")
    post_as(client, BOB, "I live in Mumbai since 2024")

    alice_topics = client.get("/topics", headers=ALICE).json()
    assert [t["current"] for t in alice_topics] == [["Delhi"]]
    assert client.get("/stats", headers=BOB).json()["remembered"] == 1
    # No header = the shared local memory, which is still empty.
    assert client.get("/topics").json() == []


def test_one_visitors_update_never_touches_another(client):
    post_as(client, ALICE, "I live in Delhi since 2024")
    post_as(client, BOB, "I live in Delhi since 2024")
    update = post_as(client, ALICE, "I moved to Pune")
    assert update["decision"]["action"] == "REPLACE"
    answer = client.post("/ask", json={"question": "Where do I live?"}, headers=BOB).json()
    assert answer["answer"] == "Richal lives in Delhi."


def test_clear_only_erases_your_memory(client):
    post_as(client, ALICE, "I live in Delhi")
    post_as(client, BOB, "I live in Goa")
    assert client.post("/reset", headers=ALICE).json() == {"space": "main", "erased": 1}
    assert client.get("/stats", headers=ALICE).json()["remembered"] == 0
    assert client.get("/stats", headers=BOB).json()["remembered"] == 1


def test_story_mode_is_private_too(client):
    client.post("/demo/next", headers=ALICE)
    client.post("/demo/next", headers=ALICE)
    assert client.get("/demo", headers=ALICE).json()["step"] == 2
    assert client.get("/demo", headers=BOB).json()["step"] == 0   # Bob starts at the beginning


def test_reviews_cannot_be_closed_by_someone_else(client):
    post_as(client, ALICE, "Server A runs Python 3.11 since 2025")
    post_as(client, ALICE, "Library X needs Python 3.11 on Server A")
    post_as(client, ALICE, "Server A migrated to Python 3.12")
    [review] = client.get("/reviews", headers=ALICE).json()
    assert client.post(f"/reviews/{review['id']}/resolve", headers=BOB).status_code == 404
    assert client.get("/reviews", headers=ALICE).json() == [review]


@pytest.mark.parametrize("bad", ["short", "has spaces in it", "x" * 65, "semi;colon-1234"])
def test_bad_visitor_id_is_refused(client, bad):
    response = client.get("/stats", headers={"X-Visitor-Id": bad})
    assert response.status_code == 400


def test_download_my_memory(client):
    post_as(client, ALICE, "I live in Delhi since 2024")
    post_as(client, ALICE, "I moved to Pune")
    post_as(client, ALICE, "Richal lives in Chennai", source="unknown")
    data = client.get("/export", headers=ALICE).json()

    assert data["app"] == "MemoryMesh" and data["format_version"] == 1
    assert data["summary"] == {"remembered": 1, "updated": 1, "ignored": 1,
                               "decisions": 2, "topics": 1}
    assert data["stories"][0]["title"] == "Where Richal lives"
    assert [m["value"] for m in data["memories"]] == ["Delhi", "Pune", "Chennai"]  # history kept
    assert [d["decision"] for d in data["decisions"]] == ["REPLACE", "REJECT"]
    assert "alice" not in str(data)                       # the visitor ID isn't in the file
    assert client.get("/export", headers=BOB).json()["memories"] == []


# --- Chat and time travel (Phase C) ---------------------------------------------------------

def chat(client, message, source="me", headers=None):
    """POST /chat and return the JSON reply."""
    response = client.post("/chat", json={"message": message, "source": source},
                           headers=headers or {})
    assert response.status_code == 200, response.text
    return response.json()


def test_chat_remembers_several_facts_in_order(client):
    reply = chat(client, "Hey! I live in Delhi since 2024. I moved to Pune and I work at TCS now.")
    assert [r["decision"]["action"] for r in reply["results"]] == ["ADD", "REPLACE", "ADD"]
    # Each memory keeps the words it came from (dates included, chat openers dropped).
    assert [r["memory"]["text"] for r in reply["results"]] == [
        "I live in Delhi since 2024", "I moved to Pune", "I work at TCS",
    ]
    assert reply["answer"] is None and reply["not_understood"] == []


def test_chat_answers_questions_after_learning(client):
    reply = chat(client, "I live in Goa. Where do I live?")
    assert reply["results"][0]["card"]["title"] == "New: Richal lives in Goa."
    assert reply["answer"]["answer"] == "Richal lives in Goa."
    assert reply["answer"]["based_on_text"].startswith("Based on: you")


def test_chat_question_only(client):
    chat(client, "I drink tea at home")
    reply = chat(client, "what do I drink at home")       # no "?" needed
    assert reply["results"] == []
    assert reply["answer"]["answer"] == "Richal drinks tea at home."


def test_chat_keeps_unknown_sentences_as_notes_and_skips_filler(client):
    # Everything with meaning is stored; filler ("lol what") is not, and the old
    # "I couldn't turn this into a fact" never appears again.
    reply = chat(client, "I like chess. lol what. I don't drink coffee anymore")
    assert [(r["memory"]["value"], r["understood_by"]) for r in reply["results"]] == [
        ("chess", "rules"), ("I don't drink coffee", "note"),
    ]
    assert reply["results"][1]["card"]["title"] == "Noted: “I don't drink coffee”."
    assert reply["not_understood"] == []  # something was stored, so no noise about "lol"


def test_chat_says_why_nothing_was_stored(client):
    reply = chat(client, "lol what")
    assert reply["results"] == []
    assert "Nothing to remember" in reply["not_understood"][0]["reason"]
    assert "couldn't turn" not in str(reply)


def test_chat_carries_dependency_warnings(client):
    chat(client, "Server A runs Python 3.11 since 2025. Library X needs Python 3.11 on Server A.")
    reply = chat(client, "Server A migrated to Python 3.12")
    assert reply["results"][0]["warnings"][0]["message"].startswith("⚠️ Library X may break")


def test_chat_source_and_privacy(client):
    chat(client, "I live in Pune", headers=ALICE)
    reply = chat(client, "Richal lives in Chennai", source="unknown", headers=ALICE)
    assert reply["results"][0]["card"]["colour"] == "red"
    assert chat(client, "Where do I live?", headers=BOB)["answer"]["answer"].startswith("My memory is empty")


def test_chat_empty_message_is_refused(client):
    assert client.post("/chat", json={"message": "   "}).status_code == 422


def test_time_travel_topics(client):
    chat(client, "I live in Delhi since 2024. I moved to Pune in March 2026.")
    chat(client, "Richal lives in Mumbai", source="unknown")      # rejected: never shown
    chat(client, "I work at Infosys since June 2025")

    past = client.get("/topics?as_of=2025-01-15").json()
    assert [t["title"] for t in past] == ["Where Richal lives"]     # the job hadn't started
    [lives] = past
    assert [(l["value"], l["state"]) for l in lives["lines"]] == [("Delhi", "current")]
    assert lives["story"] == "On 15 Jan 2025: Richal lived in Delhi."

    later = {t["title"]: t for t in client.get("/topics?as_of=2026-04-01").json()}
    assert [(l["value"], l["state"]) for l in later["Where Richal lives"]["lines"]] == [
        ("Delhi", "old"), ("Pune", "current"),
    ]
    assert later["Where Richal works"]["current"] == ["Infosys"]


def test_time_travel_hides_reviews(client):
    chat(client, "Server A runs Python 3.11 since 2025. Library X needs Python 3.11 on Server A.")
    chat(client, "Server A migrated to Python 3.12")
    today = {t["title"]: t for t in client.get("/topics").json()}
    assert today["What Library X needs"]["lines"][0]["needs_review"] is True
    # Viewed from the past, the warning (which is about today) isn't shown.
    import datetime
    when = datetime.date.today().isoformat()
    past = {t["title"]: t for t in client.get(f"/topics?as_of={when}").json()}
    assert past["What Library X needs"]["lines"][0]["needs_review"] is False


def test_timeline_range(client):
    import datetime
    today = datetime.date.today().isoformat()
    assert client.get("/timeline").json() == {"start": today, "end": today, "dates": []}
    chat(client, "I live in Delhi since 2024. I moved to Pune in March 2026.")
    chat(client, "Richal lives in Mumbai in 2020", source="unknown")  # rejected: not on the line
    data = client.get("/timeline").json()
    assert data["start"] == "2024-01-01"
    assert data["dates"] == ["2024-01-01", "2026-03-01"]
    assert data["end"] >= today


def test_time_travel_rejects_bad_dates(client):
    assert client.get("/topics?as_of=not-a-date").status_code == 422


# --- Compare mode and the benchmark (Phase D) ------------------------------------------------

def test_compare_shows_where_a_naive_memory_goes_wrong(client):
    chat(client, "I live in Pune since 2025")
    chat(client, "Richal lives in Mumbai", source="unknown")      # a rumour, told last
    reply = client.post("/compare", json={"question": "Where do I live?"}).json()
    assert reply["memorymesh"]["answer"] == "Richal lives in Pune."
    assert reply["naive"]["answer"] == "Richal lives in Mumbai."
    assert reply["naive"]["based_on_text"] == "Based on: the last thing it was told (an unknown source)"
    assert reply["same"] is False


def test_compare_agrees_on_an_ordinary_update(client):
    chat(client, "I live in Delhi since 2024. I moved to Pune in March 2026.")
    reply = client.post("/compare", json={"question": "Where do I live?"}).json()
    assert reply["naive"]["answer"] == "Richal lives in Pune."
    assert reply["same"] is True


def test_compare_is_private(client):
    chat(client, "I live in Pune", headers=ALICE)
    reply = client.post("/compare", json={"question": "Where do I live?"}, headers=BOB).json()
    assert reply["naive"]["answer"] == "I don't know."


def test_benchmark_endpoint_runs_for_real(client):
    data = client.get("/benchmark").json()
    assert data["scenarios"] >= 60
    assert data["overall"]["memorymesh"] > data["overall"]["naive"]
    assert {c["key"] for c in data["categories"]} >= {"replace", "dependency", "temporal"}
    assert len(data["results"]) == data["scenarios"]


# --- Reset to demo (Phase E) -------------------------------------------------------------------

def test_reset_to_demo_replaces_only_my_memory(client):
    chat(client, "I live in Bangalore", headers=ALICE)
    chat(client, "I live in Goa", headers=BOB)
    stats = client.post("/demo/load", headers=ALICE).json()
    assert stats["decisions"] == 8                       # the whole story, at once
    topics = client.get("/topics", headers=ALICE).json()
    assert stats["remembered"] == sum(len(t["current"]) for t in topics)
    titles = {t["title"] for t in topics}
    assert {"Where Richal lives", "What Library X needs"} <= titles
    lives = next(t for t in client.get("/topics", headers=ALICE).json() if t["title"] == "Where Richal lives")
    assert lives["current"] == ["Pune"]                   # Bangalore was erased first
    # The dependency warning is part of the story.
    assert client.get("/reviews", headers=ALICE).json()[0]["fact"] == "Library X needs Python 3.11"
    # Bob's memory is untouched.
    assert client.post("/ask", json={"question": "Where do I live?"}, headers=BOB).json()["answer"] == "Richal lives in Goa."


def test_reset_to_demo_is_always_the_same(client):
    first = client.post("/demo/load").json()
    chat(client, "I live in Chennai")
    second = client.post("/demo/load").json()
    assert first == second
