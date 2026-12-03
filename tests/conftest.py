"""Shared pytest setup. pytest loads this file automatically before any test.

The fixture below runs for EVERY test (autouse=True). It hides any real API
key and online database address from your .env file, so tests never call a
real LLM or touch a real database over the internet. Tests that want the LLM
path turn it on explicitly with fakes; tests/test_pg.py uses its OWN setting
(MEMORYMESH_TEST_DATABASE_URL) and is skipped when that is empty.
"""

import pytest


@pytest.fixture(autouse=True)
def no_real_llm(monkeypatch):
    """Make sure no test can accidentally use a real LLM key or online database."""
    monkeypatch.setenv("LLM_API_KEY", "")
    # The older tests were written about "Richal"; visitors are called "you"
    # (tests/test_speaker.py checks that with this setting removed).
    monkeypatch.setenv("MEMORYMESH_USER_NAME", "Richal")
    monkeypatch.setenv("GROQ_API_KEY", "")  # voice typing: never a real speech service
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "")
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "")
    from memorymesh import voice
    voice.LAST_ERROR.clear()
    monkeypatch.delenv("DATABASE_URL", raising=False)
    # Personal .env choices must not change how tests behave.
    monkeypatch.delenv("LLM_JUDGES_CONFLICTS", raising=False)
    # The "last AI reader error" (shown by /health) must not leak between tests.
    from memorymesh import service
    service.LAST_AI_ERROR.clear()
