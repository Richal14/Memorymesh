"""Voice typing: POST /transcribe and memorymesh/voice.py.

The Groq service is never called: tests replace voice.make_client with a fake
that records what it was sent and replies like Whisper would.
"""

import pytest
from fastapi.testclient import TestClient

import api
from memorymesh import voice

AUDIO = b"\x00\x01fake-audio" * 100


class FakeTranscriptions:
    """Stands in for client.audio.transcriptions; remembers the last call."""

    def __init__(self, text="I moved to Pune", error=None):
        self.text, self.error, self.calls = text, error, []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        return type("Reply", (), {"text": self.text})()


class FakeClient:
    """A fake OpenAI client with only .audio.transcriptions."""

    def __init__(self, transcriptions):
        self.audio = type("Audio", (), {"transcriptions": transcriptions})()


@pytest.fixture
def groq(monkeypatch):
    """Pretend a Groq key is set and capture what would be sent to Groq."""
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_not_real")
    fake = FakeTranscriptions()
    monkeypatch.setattr(voice, "make_client", lambda: FakeClient(fake))
    return fake


@pytest.fixture
def client(tmp_path):
    """An API on a throwaway database."""
    return TestClient(api.create_app(str(tmp_path / "test.db")))


def send(client, body=AUDIO, content_type="audio/mp4", lang=None):
    """POST a recording the way the browser does (raw body + its format)."""
    url = "/transcribe" + (f"?lang={lang}" if lang else "")
    return client.post(url, content=body, headers={"Content-Type": content_type})


def test_iphone_recording_becomes_text(client, groq):
    response = send(client)
    assert response.status_code == 200
    assert response.json() == {"text": "I moved to Pune"}
    call = groq.calls[0]
    assert call["file"] == ("voice.mp4", AUDIO, "audio/mp4")
    assert call["language"] == "en"
    assert call["model"] == "whisper-large-v3-turbo"
    assert client.get("/health").json()["voice"]["service"] == "groq"


@pytest.mark.parametrize("content_type, name", [
    ("audio/webm;codecs=opus", "voice.webm"),  # Chrome
    ("audio/ogg;codecs=opus", "voice.ogg"),    # Firefox
    ("audio/mp4", "voice.mp4"),                # iPhone / iPad / Safari
])
def test_every_browser_format_is_accepted(client, groq, content_type, name):
    assert send(client, content_type=content_type).status_code == 200
    assert groq.calls[0]["file"][0] == name


@pytest.mark.parametrize("lang", ["hi", "kn", "en"])
def test_hindi_and_kannada_are_passed_on(client, groq, lang):
    assert send(client, lang=lang).status_code == 200
    assert groq.calls[0]["language"] == lang


def test_unknown_language_is_refused(client, groq):
    assert send(client, lang="xx").status_code == 422
    assert groq.calls == []


def test_without_a_key_it_says_so_and_nothing_breaks(client):
    response = send(client)
    assert response.status_code == 503
    assert "isn't set up" in response.json()["detail"]
    assert client.get("/transcribe").json()["available"] is False
    assert client.get("/health").json()["voice"]["configured"] is False


def test_available_when_a_key_is_set(client, groq):
    info = client.get("/transcribe").json()
    assert info["available"] is True
    assert set(info["languages"]) == {"en", "hi", "kn"}
    assert client.get("/health").json()["voice"]["configured"] is True


def test_not_audio_is_refused(client, groq):
    response = send(client, content_type="application/json")
    assert response.status_code == 415
    assert groq.calls == []


def test_empty_recording(client, groq):
    response = send(client, body=b"")
    assert response.status_code == 422
    assert "empty" in response.json()["detail"]


def test_too_long_recording(client, groq):
    response = send(client, body=b"x" * (voice.MAX_AUDIO_BYTES + 1))
    assert response.status_code == 413
    assert groq.calls == []


def test_silence_gives_a_friendly_message(client, groq):
    groq.text = "   "
    response = send(client)
    assert response.status_code == 422
    assert "didn't hear any words" in response.json()["detail"]


def test_groq_failure_is_friendly_and_hides_details(client, groq):
    groq.error = RuntimeError("401 invalid key gsk_secret")
    response = send(client)
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert "try again" in detail
    assert "gsk_" not in detail and "401" not in detail


def test_audio_is_never_stored(client, groq, tmp_path):
    """Nothing about the recording lands in the database or next to it."""
    before = {p.name for p in tmp_path.iterdir()}
    assert send(client).status_code == 200
    after = {p.name for p in tmp_path.iterdir()}
    assert after == before  # no audio file written
    assert client.get("/stats").json()["remembered"] == 0  # and nothing remembered


def test_transcribing_does_not_remember_anything_by_itself(client, groq):
    """The text goes back to the box; only pressing send remembers it."""
    send(client)
    assert client.get("/topics").json() == []


# ---------------------------------------------------------------------------
# Cloudflare Workers AI (used first when its two settings are present)
# ---------------------------------------------------------------------------
@pytest.fixture
def cloudflare(monkeypatch):
    """Pretend Cloudflare is set up and capture what would be sent to it."""
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "acct123")
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "cf-secret-token")
    calls = []
    reply = {"result": {"text": " Ich bin hier "}, "success": True}

    def fake_post(url, token, body):
        calls.append({"url": url, "token": token, "body": body})
        if isinstance(reply, Exception):
            raise reply
        return reply

    monkeypatch.setattr(voice, "cloudflare_post", fake_post)
    return calls


def test_cloudflare_turns_a_recording_into_text(client, cloudflare):
    import base64
    response = send(client, lang="kn")
    assert response.status_code == 200
    assert response.json() == {"text": "Ich bin hier"}  # spaces trimmed
    call = cloudflare[0]
    assert call["url"].endswith("/accounts/acct123/ai/run/@cf/openai/whisper-large-v3-turbo")
    assert call["token"] == "cf-secret-token"
    assert base64.b64decode(call["body"]["audio"]) == AUDIO
    assert call["body"]["language"] == "kn"


def test_cloudflare_is_preferred_over_groq(client, cloudflare, groq):
    assert send(client).status_code == 200
    assert len(cloudflare) == 1 and groq.calls == []
    assert client.get("/health").json()["voice"]["service"] == "cloudflare"


def test_cloudflare_needs_both_settings(client, monkeypatch):
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "acct123")
    assert client.get("/transcribe").json()["available"] is False


def test_cloudflare_failure_is_friendly_and_health_explains_safely(client, monkeypatch, cloudflare):
    def broken(url, token, body):
        raise RuntimeError(f"403 bad token {token} for account acct123")
    monkeypatch.setattr(voice, "cloudflare_post", broken)
    response = send(client)
    assert response.status_code == 422
    assert "try again" in response.json()["detail"]
    last = client.get("/health").json()["voice"]["last_error"]
    assert "403" in last["error"]
    assert "cf-secret-token" not in str(last) and "acct123" not in str(last)


def test_cloudflare_unsuccessful_reply(client, monkeypatch, cloudflare):
    monkeypatch.setattr(voice, "cloudflare_post", lambda url, token, body: {"success": False, "errors": [{}]})
    assert send(client).status_code == 422
