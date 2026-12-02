"""Tests for the rule-based decision logic in memorymesh/rules.py.

These tests need no database: rules.decide() only looks at its inputs.
pytest runs every function whose name starts with "test_".
"""

import pytest

from memorymesh.models import ACTIVE, ADD, COEXIST, MODIFY, REJECT, REPLACE, Fact, Memory
from memorymesh.rules import decide, is_refinement, normalize


def make_memory(memory_id=1, attribute="lives_in", value="Delhi", context="general",
                source="user", confidence=0.9, valid_from="2025-01-01"):
    """Build an existing Memory with sensible defaults, so tests stay short."""
    return Memory(
        id=memory_id, subject="Richal", attribute=attribute, value=value, text="",
        context=context, source=source, confidence=confidence,
        valid_from=valid_from, valid_to=None, created_at="2025-01-01T00:00:00",
        status=ACTIVE,
    )


def make_fact(attribute="lives_in", value="Pune", **kwargs):
    """Build a new Fact about Richal."""
    return Fact(subject="Richal", attribute=attribute, value=value, **kwargs)


# --- One test per decision type -------------------------------------------

def test_add_when_nothing_is_known():
    decision = decide(make_fact(valid_from="2026-03-01"), existing=[])
    assert decision.action == ADD
    assert decision.related_memory_id is None


def test_replace_when_single_valued_fact_changes():
    old = make_memory(value="Delhi")
    decision = decide(make_fact(value="Pune", valid_from="2026-03-01"), [old])
    assert decision.action == REPLACE
    assert decision.related_memory_id == old.id
    assert "Delhi" in decision.reason and "Pune" in decision.reason


def test_modify_when_new_value_adds_detail():
    old = make_memory(attribute="works_at", value="Infosys")
    fact = make_fact(attribute="works_at", value="Infosys as a data analyst",
                     valid_from="2026-03-01")
    assert decide(fact, [old]).action == MODIFY


def test_coexist_when_contexts_differ():
    old = make_memory(attribute="drinks", value="tea", context="home")
    fact = make_fact(attribute="drinks", value="coffee", context="work",
                     valid_from="2026-03-01")
    assert decide(fact, [old]).action == COEXIST


def test_coexist_for_multi_valued_attribute():
    old = make_memory(attribute="likes", value="tea")
    fact = make_fact(attribute="likes", value="coffee", valid_from="2026-03-01")
    assert decide(fact, [old]).action == COEXIST


def test_reject_weaker_evidence():
    # The CLAUDE.md example: the user said it with 0.95 confidence, the new
    # fact is a low-confidence guess from chat.
    old = make_memory(attribute="diet", value="vegetarian", confidence=0.95)
    fact = make_fact(attribute="diet", value="eats meat", source="chat_inference",
                     confidence=0.3, valid_from="2026-03-01")
    decision = decide(fact, [old])
    assert decision.action == REJECT
    assert "Weaker evidence" in decision.reason


# --- Edge cases -------------------------------------------------------------

def test_reject_duplicate_ignoring_case_and_punctuation():
    old = make_memory(value="Pune")
    decision = decide(make_fact(value="  pune! ", valid_from="2026-03-01"), [old])
    assert decision.action == REJECT
    assert "Duplicate" in decision.reason


def test_reject_outdated_fact():
    # We know Richal lives in Pune since 2026. A fact dated 2020 arrives late.
    old = make_memory(value="Pune", valid_from="2026-03-01")
    fact = make_fact(value="Mumbai", valid_from="2020-06-01")
    decision = decide(fact, [old])
    assert decision.action == REJECT
    assert "Outdated" in decision.reason


def test_reject_less_detailed_version():
    old = make_memory(attribute="works_at", value="Infosys as a data analyst")
    fact = make_fact(attribute="works_at", value="Infosys", valid_from="2026-03-01")
    assert decide(fact, [old]).action == REJECT


def test_small_confidence_drop_still_replaces():
    # 0.9 vs 0.8 is within the margin, so newer information should still win.
    old = make_memory(value="Delhi", confidence=0.9)
    fact = make_fact(value="Pune", confidence=0.8, valid_from="2026-03-01")
    assert decide(fact, [old]).action == REPLACE


def test_negation_is_not_a_refinement():
    old = make_memory(attribute="diet", value="vegetarian")
    fact = make_fact(attribute="diet", value="not vegetarian", valid_from="2026-03-01")
    # Same strength and newer, so it is a real change: REPLACE, never MODIFY.
    assert decide(fact, [old]).action == REPLACE


# --- Helper functions -----------------------------------------------------

def test_normalize():
    assert normalize("  Pune,  India! ") == "pune india"


@pytest.mark.parametrize(
    "old, new, expected",
    [
        ("Infosys", "Infosys as a data analyst", True),
        ("Infosys", "Infosys", False),          # same words: not more detailed
        ("Infosys", "TCS", False),
        ("vegetarian", "not vegetarian", False),  # negation flips meaning
    ],
)
def test_is_refinement(old, new, expected):
    assert is_refinement(old, new) is expected


# --- Input validation -------------------------------------------------------

def test_fact_rejects_bad_confidence():
    with pytest.raises(ValueError):
        make_fact(confidence=1.5)


def test_fact_rejects_empty_value():
    with pytest.raises(ValueError):
        make_fact(value="   ")


def test_fact_normalizes_attribute():
    assert make_fact(attribute="  Lives In ").attribute == "lives_in"


# --- Several values at once, but not opposites ---------------------------------------
def test_multi_valued_opposites_are_a_contradiction():
    # "kind" and "a doctor" can both be true; "kind" and "not kind" can't.
    old = make_memory(attribute="description", value="kind")
    decision = decide(make_fact(attribute="description", value="not kind", valid_from="2026-01-01"), [old])
    assert decision.action == REPLACE and "Contradicts" in decision.reason


def test_multi_valued_opposite_words_are_a_contradiction():
    old = make_memory(attribute="description", value="a good girl")
    decision = decide(make_fact(attribute="description", value="a bad girl", valid_from="2026-01-01"), [old])
    assert decision.action == REPLACE


def test_multi_valued_different_values_still_coexist():
    old = make_memory(attribute="description", value="kind")
    decision = decide(make_fact(attribute="description", value="a doctor"), [old])
    assert decision.action == COEXIST
