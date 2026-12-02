"""Online safety: rate limits, input size limits and the health check."""

import pytest
from fastapi.testclient import TestClient

from api import create_app
from memorymesh.ratelimit import RateLimiter, client_address

ME = {"X-Visitor-Id": "ratelimit-test-0001"}


def test_limiter_allows_up_to_the_limit_then_refuses():
    limiter = RateLimiter(limit=3, window=60)
    assert [limiter.allow("a", now=t) for t in (0, 1, 2, 3)] == [True, True, True, False]


def test_limiter_forgets_old_requests():
    limiter = RateLimiter(limit=2, window=60)
    assert limiter.allow("a", now=0) and limiter.allow("a", now=1)
    assert not limiter.allow("a", now=30)
    assert limiter.allow("a", now=61)  # the request at 0 s is now older than a minute


def test_limiter_counts_each_visitor_separately():
    limiter = RateLimiter(limit=1, window=60)
    assert limiter.allow("a", now=0)
    assert limiter.allow("b", now=0)
    assert not limiter.allow("a", now=1)


def test_limit_zero_means_no_limit():
    limiter = RateLimiter(limit=0)
    assert all(limiter.allow("a") for _ in range(1000))


def test_retry_after_says_when_to_come_back():
    limiter = RateLimiter(limit=1, window=60)
    limiter.allow("a", now=0)
    assert limiter.retry_after("a", now=20) == 41


def test_client_address_uses_the_first_forwarded_address():
    assert client_address({"x-forwarded-for": "1.2.3.4, 10.0.0.1"}, "9.9.9.9") == "1.2.3.4"
    assert client_address({}, "9.9.9.9") == "9.9.9.9"


@pytest.fixture
def strict(tmp_path):
    """An API that allows only 3 changes and 10 requests per minute."""
    app = create_app(str(tmp_path / "test.db"), writes_per_minute=3, reads_per_minute=10)
    with TestClient(app) as test_client:
        yield test_client


def test_too_many_changes_get_a_friendly_429(strict):
    codes = [strict.post("/facts", headers=ME, json={"sentence": f"I like sport {i}"}).status_code
             for i in range(4)]
    assert codes == [201, 201, 201, 429]
    refused = strict.post("/facts", headers=ME, json={"sentence": "I like chess"})
    assert "wait" in refused.json()["detail"]
    assert int(refused.headers["Retry-After"]) >= 1


def test_reading_has_its_own_bigger_limit(strict):
    codes = [strict.get("/stats", headers=ME).status_code for _ in range(11)]
    assert codes[:10] == [200] * 10 and codes[10] == 429


def test_visitors_behind_different_addresses_are_limited_separately(strict):
    for i in range(3):
        strict.post("/facts", headers={**ME, "X-Forwarded-For": "1.1.1.1"}, json={"sentence": f"I like a{i}"})
    blocked = strict.post("/facts", headers={**ME, "X-Forwarded-For": "1.1.1.1"}, json={"sentence": "I like b"})
    other = strict.post("/facts", headers={**ME, "X-Forwarded-For": "2.2.2.2"}, json={"sentence": "I like b"})
    assert blocked.status_code == 429 and other.status_code == 201


def test_very_long_messages_are_refused(tmp_path):
    with TestClient(create_app(str(tmp_path / "test.db"))) as api:
        assert api.post("/chat", headers=ME, json={"message": "a" * 2001}).status_code == 422
        assert api.post("/facts", headers=ME, json={"sentence": "a" * 501}).status_code == 422
        assert api.post("/ask", headers=ME, json={"question": "a" * 501}).status_code == 422


def test_health_check(tmp_path):
    with TestClient(create_app(str(tmp_path / "test.db"))) as api:
        health = api.get("/health").json()
        assert health["status"] == "ok" and health["storage"] == "sqlite"
        assert health["ai"]["configured"] is False and health["ai"]["last_reader_error"] is None


def test_health_tells_the_key_type_but_never_the_key(tmp_path, monkeypatch):
    from api import key_type
    assert key_type("sk-or-v1-abc") == "openrouter" and key_type("AIzaXYZ") == "gemini"
    assert key_type('"sk-or-v1-abc"').startswith("unknown") and key_type("") == "none"
    monkeypatch.setenv("LLM_API_KEY", "sk-or-v1-SECRET123")
    with TestClient(create_app(str(tmp_path / "test.db"))) as api:
        health = api.get("/health").json()
    assert health["ai"]["key_type"] == "openrouter" and health["ai"]["key_has_spaces_or_quotes"] is False
    assert "SECRET123" not in str(health)
