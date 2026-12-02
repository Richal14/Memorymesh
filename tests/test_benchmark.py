"""Tests for the benchmark (memorymesh/benchmark.py, scenarios.py, naive.py).

The most important one: the numbers in results.md must match a fresh run,
so no number can go stale or be typed in by hand.
"""

import json

import pytest

from memorymesh import benchmark
from memorymesh.models import Fact
from memorymesh.naive import NaiveMemory
from memorymesh.scenarios import CATEGORIES, SCENARIOS


@pytest.fixture(scope="module")
def results():
    """One real run, shared by the tests below (it takes well under a second)."""
    return benchmark.run_benchmark()


def test_at_least_60_scenarios_in_every_category():
    assert len(SCENARIOS) >= 60
    assert len({s.id for s in SCENARIOS}) == len(SCENARIOS)          # ids are unique
    for category in CATEGORIES:
        assert sum(s.category == category for s in SCENARIOS) >= 6, category
    assert all(s.checks for s in SCENARIOS)                           # every story is checked


def test_saved_results_match_a_fresh_run(results):
    saved = json.loads(benchmark.RESULTS_JSON.read_text(encoding="utf-8"))
    assert saved == benchmark.scores(results), (
        "results are out of date: run  python -m memorymesh.benchmark"
    )


def test_results_md_shows_the_fresh_numbers(results):
    text = benchmark.RESULTS_MD.read_text(encoding="utf-8")
    total = results["scenarios"]
    for name, label in (("memorymesh", "**MemoryMesh**"), ("naive", "Naive append-only memory")):
        passed = results["overall"][name]
        assert f"| {label} | {passed} / {total} |" in text
    for category in results["categories"]:
        assert f"| {category['label']} | {category['scenarios']} |" in text


def test_only_the_hard_cases_trip_up_memorymesh(results):
    """Every designed category passes; the 'hard' ones are honest known limits."""
    for category in results["categories"]:
        if category["key"] != "hard":
            assert category["memorymesh"] == category["scenarios"], category["key"]


def test_naive_memory_is_a_fair_baseline(results):
    """It isn't a straw man: 'newest wins' gets ordinary updates and repeats right."""
    by_key = {c["key"]: c for c in results["categories"]}
    assert by_key["replace"]["naive"] == by_key["replace"]["scenarios"]
    assert by_key["duplicate"]["naive"] == by_key["duplicate"]["scenarios"]
    assert results["overall"]["naive"] < results["overall"]["memorymesh"]


def test_sentences_the_parser_misses_count_for_both(results):
    """A sentence nobody understood is lost for BOTH memories, and is listed."""
    pronoun = next(s for s in results["results"] if s["id"] == "hard-01")
    assert pronoun["not_understood"] == ["She moved to Mumbai in 2025"]
    assert not pronoun["systems"]["memorymesh"]["passed"]
    assert not pronoun["systems"]["naive"]["passed"]


def test_naive_memory_rules():
    memory = NaiveMemory()
    memory.tell(Fact("Richal", "lives_in", "Pune", source="user", valid_from="2026-03-01"))
    memory.tell(Fact("Richal", "lives_in", "Mumbai", source="unknown", valid_from="2020-01-01"))
    assert memory.current("Richal", "lives_in") == {"Mumbai"}        # newest told wins
    assert memory.as_of("Richal", "lives_in", "2026-06-01") == {"Mumbai"}  # no idea of time
    assert memory.needs_review("Library X", "requires") is False     # no dependencies
    assert memory.current("Nobody", "lives_in") == set()


def test_markdown_lists_failures_with_what_each_said(results):
    text = benchmark.markdown(results)
    assert "## Where MemoryMesh got it wrong" in text
    assert "| reject-01 | Rumour about my city | Now: Richal · lives in | Pune | Mumbai |" in text


@pytest.mark.parametrize("doc", benchmark.DOCS_WITH_SCORES, ids=lambda d: d.name)
def test_readme_and_pitch_show_the_fresh_scores(results, doc):
    """README.md and PITCH.md carry the score table between markers, never typed by hand."""
    text = doc.read_text(encoding="utf-8")
    assert benchmark.START in text and benchmark.END in text, f"{doc.name} has no score markers"
    assert benchmark.fill_scores(text, results) == text, (
        f"{doc.name} scores are out of date: run  python -m memorymesh.benchmark")
