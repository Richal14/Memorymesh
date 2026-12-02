"""Run the benchmark: MemoryMesh vs a naive append-only memory, same stories.

    python -m memorymesh.benchmark          (writes results.md and benchmark_results.json)

How it stays fair
  * Both memories get EXACTLY the same facts: each sentence is understood once
    by the shared parser, then given to both.
  * Both answer the same checks through the same three questions
    (now / on a day / needs review).
  * Every number in results.md comes from this run; nothing is typed in by hand.
    tests/test_benchmark.py re-runs it and fails if results.md is out of date.
"""

import json
import time
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from memorymesh import ask, db, dependencies, temporal
from memorymesh.engine import add_fact
from memorymesh.models import ACTIVE, Fact
from memorymesh.naive import NaiveMemory
from memorymesh.parser import ParseError, parse_sentence
from memorymesh.rules import normalize
from memorymesh.scenarios import CATEGORIES, SCENARIOS, Check, Scenario
from memorymesh.service import fact_from_parsed

NAME = "Richal"  # who "I" means in the stories
ROOT = Path(__file__).resolve().parent.parent
RESULTS_MD = ROOT / "results.md"
RESULTS_JSON = ROOT / "benchmark_results.json"
# Documents that show the headline numbers. The numbers live between these two
# markers and are rewritten by every run, so nobody ever types them by hand.
DOCS_WITH_SCORES = (ROOT / "README.md", ROOT / "PITCH.md")
START, END = "<!-- benchmark:start -->", "<!-- benchmark:end -->"


# ---------------------------------------------------------------------------
# The two memories, behind the same three questions
# ---------------------------------------------------------------------------
class MeshMemory:
    """MemoryMesh (rules only, no AI), in a fresh in-memory database."""

    def __init__(self):
        self.conn = db.connect(":memory:")

    def tell(self, fact: Fact) -> None:
        """Send one fact through the real engine."""
        add_fact(self.conn, fact, use_llm=False)

    def current(self, subject: str, attribute: str, context: str | None = None) -> set[str]:
        """Active values (for one context, falling back to general facts)."""
        active = db.find_active(self.conn, subject, attribute)
        return {m.value for m in ask.in_context(active, context)}

    def as_of(self, subject: str, attribute: str, day: str) -> set[str]:
        """Values believed true on `day` (temporal reasoning)."""
        history = db.history(self.conn, subject, attribute)
        return {m.value for m in temporal.believed_on(history, day)}

    def needs_review(self, subject: str, attribute: str) -> bool:
        """Is any current fact about this flagged "needs review"?"""
        reviews = dependencies.open_reviews_by_memory(self.conn)
        return any(m.id in reviews for m in db.find_active(self.conn, subject, attribute))

    def close(self) -> None:
        self.conn.close()


class NaiveSystem(NaiveMemory):
    """The append-only baseline (see naive.py)."""

    def close(self) -> None:
        """Nothing to close."""


SYSTEMS = {"memorymesh": MeshMemory, "naive": NaiveSystem}


# ---------------------------------------------------------------------------
# Running
# ---------------------------------------------------------------------------
@dataclass
class CheckResult:
    """One check, answered by one system."""

    check: Check
    got: set[str] | bool
    passed: bool


def ask_check(memory, check: Check):
    """Ask a memory one check; return what it said."""
    if check.kind == "now":
        return memory.current(check.subject, check.attribute, check.context)
    if check.kind == "on":
        return memory.as_of(check.subject, check.attribute, check.day)
    return memory.needs_review(check.subject, check.attribute)


def same(got, expected) -> bool:
    """Compare answers, ignoring capital letters and punctuation in values."""
    if isinstance(expected, bool):
        return got is expected
    return {normalize(v) for v in got} == {normalize(v) for v in expected}


def understand(scenario: Scenario, today: date) -> tuple[list[Fact], list[str]]:
    """Parse the story's sentences ONCE, so both memories get identical facts.

    Sentences the shared parser can't understand are left out for BOTH
    memories (and listed in the results), so that never favours either one.
    """
    facts, missed = [], []
    for text, who in scenario.steps:
        try:
            facts.append(fact_from_parsed(parse_sentence(text, NAME, today), text, who))
        except ParseError:
            missed.append(text)
    return facts, missed


def run_scenario(scenario: Scenario, today: date) -> dict:
    """Tell the story to both memories and grade every check."""
    facts, missed = understand(scenario, today)
    outcome = {"id": scenario.id, "category": scenario.category, "title": scenario.title,
               "steps": [text for text, _ in scenario.steps], "not_understood": missed,
               "systems": {}}
    for name, make in SYSTEMS.items():
        memory = make()
        for fact in facts:
            memory.tell(fact)
        results = []
        for check in scenario.checks:
            got = ask_check(memory, check)
            results.append(CheckResult(check, got, same(got, check.expect)))
        memory.close()
        outcome["systems"][name] = {
            "passed": all(r.passed for r in results),
            "checks": [{"question": describe(r.check),
                        "expected": shown(r.check.expect), "got": shown(r.got),
                        "passed": r.passed} for r in results],
        }
    return outcome


def describe(check: Check) -> str:
    """A check as a short plain question."""
    what = f"{check.subject} · {check.attribute.replace('_', ' ')}"
    if check.kind == "now":
        return f"Now: {what}" + (f" ({check.context})" if check.context else "")
    if check.kind == "on":
        return f"On {check.day}: {what}"
    return f"Needs review? {what}"


def shown(value) -> str:
    """An answer as text: "Pune", "tea + coffee", "nothing", "yes"/"no"."""
    if isinstance(value, bool):
        return "yes" if value else "no"
    return " + ".join(sorted(value)) if value else "nothing"


def run_benchmark(today: date | None = None) -> dict:
    """Run every scenario on both memories. Returns the full results."""
    today = today or date.today()
    started = time.perf_counter()
    scenarios = [run_scenario(s, today) for s in SCENARIOS]
    elapsed_ms = round((time.perf_counter() - started) * 1000)

    categories = []
    for key, label in CATEGORIES.items():
        mine = [s for s in scenarios if s["category"] == key]
        categories.append({
            "key": key, "label": label, "scenarios": len(mine),
            **{name: sum(s["systems"][name]["passed"] for s in mine) for name in SYSTEMS},
        })
    total = len(scenarios)
    return {
        "scenarios": total,
        "checks": sum(len(s["systems"]["memorymesh"]["checks"]) for s in scenarios),
        "elapsed_ms": elapsed_ms,
        "overall": {name: sum(s["systems"][name]["passed"] for s in scenarios) for name in SYSTEMS},
        "categories": categories,
        "results": scenarios,
    }


# ---------------------------------------------------------------------------
# Reporting
# ---------------------------------------------------------------------------
def percent(part: int, whole: int) -> str:
    """"57 / 66" -> "86%"."""
    return f"{round(100 * part / whole)}%" if whole else "–"


def scores(results: dict) -> dict:
    """Only the numbers (what the test compares to the saved results)."""
    return {
        "scenarios": results["scenarios"],
        "checks": results["checks"],
        "overall": results["overall"],
        "categories": [{k: c[k] for k in ("key", "scenarios", "memorymesh", "naive")}
                       for c in results["categories"]],
    }


def markdown(results: dict) -> str:
    """results.md, built only from the run's numbers."""
    total = results["scenarios"]
    mesh, naive = results["overall"]["memorymesh"], results["overall"]["naive"]
    lines = [
        "# Benchmark results",
        "",
        "MemoryMesh vs a naive append-only memory (\"keep everything, the newest message wins\"),",
        f"on **{total} conflict scenarios** ({results['checks']} checks). Both memories get exactly the",
        "same parsed facts; only the memory logic differs. MemoryMesh ran with its built-in",
        "rules only (no AI, no internet).",
        "",
        "| | Scenarios passed | Accuracy |",
        "|---|---:|---:|",
        f"| **MemoryMesh** | {mesh} / {total} | **{percent(mesh, total)}** |",
        f"| Naive append-only memory | {naive} / {total} | {percent(naive, total)} |",
        "",
        "## By category",
        "",
        "| Category | Scenarios | MemoryMesh | Naive memory |",
        "|---|---:|---:|---:|",
    ]
    for c in results["categories"]:
        lines.append(f"| {c['label']} | {c['scenarios']} | {c['memorymesh']} ({percent(c['memorymesh'], c['scenarios'])}) "
                     f"| {c['naive']} ({percent(c['naive'], c['scenarios'])}) |")

    def failures(name: str) -> list[str]:
        rows = []
        for s in results["results"]:
            for check in s["systems"][name]["checks"]:
                if not check["passed"]:
                    note = (f" (not understood: “{'”, “'.join(s['not_understood'])}”)"
                            if s["not_understood"] else "")
                    rows.append(f"| {s['id']} | {s['title']}{note} | {check['question']} | "
                                f"{check['expected']} | {check['got']} |")
        return rows

    for name, title in (("memorymesh", "Where MemoryMesh got it wrong"),
                        ("naive", "Where the naive memory got it wrong")):
        rows = failures(name)
        lines += ["", f"## {title}", ""]
        if rows:
            lines += ["| Scenario | Story | Question | Correct answer | It said |",
                      "|---|---|---|---|---|", *rows]
        else:
            lines.append("Nothing: every check passed.")

    lines += [
        "",
        "## How to reproduce",
        "",
        "```powershell",
        ".\\.venv\\Scripts\\python.exe -m memorymesh.benchmark",
        "```",
        "",
        f"The stories are in `memorymesh/scenarios.py`; the naive memory is `memorymesh/naive.py`. "
        f"This run took {results['elapsed_ms']} ms. `tests/test_benchmark.py` re-runs the benchmark "
        "and fails if these numbers are out of date.",
        "",
    ]
    return "\n".join(lines)


def headline(results: dict) -> str:
    """The short score table for README.md / PITCH.md (only from the run's numbers)."""
    total = results["scenarios"]
    mesh, naive = results["overall"]["memorymesh"], results["overall"]["naive"]
    return "\n".join([
        f"Tested on **{total} conflict stories**; both memories got exactly the same facts:",
        "",
        "| | Stories handled correctly |",
        "|---|---:|",
        f"| 🧠 **MemoryMesh** (built-in rules, no AI) | **{mesh} / {total} ({percent(mesh, total)})** |",
        f"| 🗑️ Normal memory (the newest message wins) | {naive} / {total} ({percent(naive, total)}) |",
        "",
        "Every category, and the stories MemoryMesh still gets wrong, are in [results.md](results.md).",
    ])


def fill_scores(text: str, results: dict) -> str:
    """Put the fresh headline between the benchmark markers in a document."""
    if START not in text or END not in text:
        return text
    before, rest = text.split(START, 1)
    after = rest.split(END, 1)[1]
    return f"{before}{START}\n{headline(results)}\n{END}{after}"


def main() -> None:
    """Run, then write results.md, benchmark_results.json and the README/PITCH scores."""
    results = run_benchmark()
    RESULTS_MD.write_text(markdown(results), encoding="utf-8")
    RESULTS_JSON.write_text(json.dumps(scores(results), indent=2), encoding="utf-8")
    for doc in DOCS_WITH_SCORES:
        if doc.exists():
            doc.write_text(fill_scores(doc.read_text(encoding="utf-8"), results), encoding="utf-8")
    total = results["scenarios"]
    print(f"{total} scenarios, {results['checks']} checks, {results['elapsed_ms']} ms")
    for name in SYSTEMS:
        passed = results["overall"][name]
        print(f"  {name:11} {passed:3} / {total}  ({percent(passed, total)})")
    print(f"Wrote {RESULTS_MD.name}, {RESULTS_JSON.name} and the scores in README.md / PITCH.md")


if __name__ == "__main__":
    main()
