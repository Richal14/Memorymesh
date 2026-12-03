"""Visitors are "you", never someone else's name, until they tell us theirs.

"I live in Pune" -> "You live in Pune" (topic "Where you live").
"My name is Asha" -> from then on "Asha lives in Pune", and questions about
"Asha" find the visitor's own facts.
"""

import json

import pytest
from fastapi.testclient import TestClient

import api
from memorymesh import phrasing
from memorymesh.models import SPEAKER, Fact


@pytest.fixture
def client(tmp_path, monkeypatch):
    """An API on a throwaway database, with NO default name (like the live site)."""
    monkeypatch.delenv("MEMORYMESH_USER_NAME", raising=False)
    return TestClient(api.create_app(str(tmp_path / "test.db")))


def chat(client, message, visitor="visitor-aaaa"):
    response = client.post("/chat", json={"message": message, "source": "me"},
                           headers={"X-Visitor-Id": visitor})
    assert response.status_code == 200, response.text
    return response.json()


def test_i_sentences_say_you(client):
    reply = chat(client, "I live in Pune")
    text = json.dumps(reply)
    assert "Richal" not in text
    assert reply["results"][0]["topic"]["title"] == "Where you live"
    assert "You live in Pune" in text


def test_a_move_reads_naturally(client):
    chat(client, "I live in Delhi")
    reply = chat(client, "I moved to Pune")
    assert "You now live in Pune" in json.dumps(reply)


def test_questions_about_yourself(client):
    chat(client, "I live in Pune")
    answer = chat(client, "Where do I live?")["answer"]["answer"]
    assert "Pune" in answer and "Richal" not in answer


def test_name_is_used_once_told(client):
    chat(client, "I live in Pune")
    named = chat(client, "My name is Asha")
    assert "Your name is Asha" in json.dumps(named["results"][0]["card"])
    reply = chat(client, "I work at Infosys")
    text = json.dumps(reply)
    assert "Asha works at Infosys" in text and "You " not in text
    # A question with the name finds the visitor's own facts.
    answer = chat(client, "Where does Asha live?")["answer"]["answer"]
    assert "Pune" in answer


def test_each_visitor_keeps_their_own_name(client):
    chat(client, "My name is Asha", visitor="visitor-aaaa")
    reply = chat(client, "I live in Goa", visitor="visitor-bbbb")
    assert "Asha" not in json.dumps(reply)
    assert "You live in Goa" in json.dumps(reply)


def test_my_brother_is_your_brother(client):
    reply = chat(client, "My brother lives in Goa")
    assert reply["results"][0]["topic"]["title"] == "Where your brother lives"


@pytest.mark.parametrize("attribute, value, expected", [
    ("lives_in", "Pune", "You live in Pune"),
    ("diet", "vegetarian", "You are vegetarian"),
    ("likes", "chess", "You like chess"),
    ("plays", "the violin", "You play the violin"),
])
def test_second_person_sentences(attribute, value, expected):
    assert phrasing.sentence(Fact(SPEAKER, attribute, value)) == expected


def test_other_people_are_unchanged():
    assert phrasing.sentence(Fact("Riya", "lives_in", "Pune")) == "Riya lives in Pune"
    assert phrasing.topic_title("Riya", "lives_in") == "Where Riya lives"


def test_a_value_containing_you_is_left_alone():
    assert phrasing.sentence(Fact(SPEAKER, "likes", "the song You Belong")) == "You like the song You Belong"
