"""Shared pytest setup. pytest loads this file automatically before any test.

The fixture below runs for EVERY test (autouse=True). It hides any real API
key from your .env file, so tests never call a real LLM over the internet.
Tests that want the LLM path turn it on explicitly with fakes.
"""

import pytest


@pytest.fixture(autouse=True)
def no_real_llm(monkeypatch):
    """Make sure no test can accidentally use a real LLM key."""
    monkeypatch.setenv("LLM_API_KEY", "")
