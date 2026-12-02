"""Pre-flight check: run this a few minutes before presenting.

    python demo_check.py

It plays every step of the demo against a THROWAWAY database (your real
memory is never touched) and prints a tick or a cross for each one, then a
short list of things only a human can check. No internet or AI key needed.
"""

import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
results = []  # (passed, description)


def check(description: str, passed: bool, detail: str = "") -> None:
    """Record and print one result (plain ASCII: some Windows consoles can't print emoji)."""
    results.append((passed, description))
    mark = "OK  " if passed else "FAIL"
    print(f"  [{mark}] {description}" + (f"  ->  {detail}" if detail and not passed else ""))


def main() -> int:
    print("\nMemoryMesh pre-flight check\n")

    # --- Things the demo needs on this computer ---------------------------------
    print("This computer")
    check("Python packages installed", _imports_ok())
    node = shutil.which("node") or (Path(r"C:\Program Files\nodejs\node.exe").exists() and "found")
    check("Node.js installed (for the web app)", bool(node))
    check("Frontend packages installed (web/node_modules)", (ROOT / "web" / "node_modules").exists(),
          "run: python dev.py  (it installs them on first start)")

    if not _imports_ok():
        return _finish()

    # --- The demo, step by step, on a throwaway database --------------------------
    from fastapi.testclient import TestClient

    from api import create_app
    from memorymesh.demo import DEMO_FACTS

    workdir = Path(tempfile.mkdtemp(prefix="memorymesh-check-"))
    visitor = {"X-Visitor-Id": "preflight-check-0001"}
    try:
        with TestClient(create_app(str(workdir / "check.db"))) as api:
            print("\nStory mode")
            api.post("/reset?space=demo", headers=visitor)
            status = api.get("/demo", headers=visitor).json()
            check(f"Demo has {status['total']} facts, each with a caption",
                  status["total"] == len(DEMO_FACTS) and bool(status["next_caption"]))
            replies = [api.post("/demo/next", headers=visitor).json() for _ in DEMO_FACTS]
            check("Every demo fact plays", all(r["result"] for r in replies))
            check("Demo ends with the dependency warning",
                  bool(replies[-1]["result"]["warnings"]), str(replies[-1]["result"]["warnings"]))
            check("Demo says it's finished", replies[-1]["done"] is True)

            print("\nReset to demo (the safety net)")
            stats = api.post("/demo/load", headers=visitor).json()
            check("Reset to demo fills the memory instantly", stats["decisions"] > 0, str(stats))

            print("\nChat")
            api.post("/reset", headers=visitor)
            reply = api.post("/chat", headers=visitor, json={
                "message": "Hey! I live in Delhi since 2024. I moved to Pune in March 2026 and I work at TCS now.",
            }).json()
            actions = [r["decision"]["action"] for r in reply["results"]]
            check("One message -> three facts (new, update, new)", actions == ["ADD", "REPLACE", "ADD"],
                  str(actions))
            rumour = api.post("/chat", headers=visitor,
                              json={"message": "Richal lives in Mumbai", "source": "unknown"}).json()
            check("A rumour from an unknown source is ignored",
                  rumour["results"][0]["decision"]["action"] == "REJECT")
            answer = api.post("/chat", headers=visitor, json={"message": "Where did I live in 2025?"}).json()
            check("Question about the past is answered",
                  answer["answer"]["answer"] == "In 2025: Richal lived in Delhi.", answer["answer"]["answer"])

            print("\nCompare mode, time travel, proof")
            compare = api.post("/compare", headers=visitor, json={"question": "Where do I live?"}).json()
            check("Normal memory believes the rumour, MemoryMesh doesn't",
                  "Mumbai" in compare["naive"]["answer"] and "Pune" in compare["memorymesh"]["answer"],
                  f"{compare['naive']['answer']} / {compare['memorymesh']['answer']}")
            past = api.get("/topics?as_of=2025-06-01", headers=visitor).json()
            check("Time travel to Jun 2025 shows Delhi",
                  any(t["current"] == ["Delhi"] for t in past))
            bench = api.get("/benchmark").json()
            check(f"Benchmark runs: MemoryMesh {bench['overall']['memorymesh']}/{bench['scenarios']}, "
                  f"normal memory {bench['overall']['naive']}/{bench['scenarios']}",
                  bench["overall"]["memorymesh"] > bench["overall"]["naive"])
            api.post("/reset", headers=visitor)
    finally:
        shutil.rmtree(workdir, ignore_errors=True)

    return _finish()


def _imports_ok() -> bool:
    """Can the backend's packages be imported?"""
    try:
        import dotenv, fastapi, httpx, uvicorn  # noqa: F401, E401
        return True
    except ImportError:
        return False


def _finish() -> int:
    """Print the summary and the human checklist; return the exit code."""
    failed = [description for passed, description in results if not passed]
    print("\n" + ("All checks passed." if not failed else f"{len(failed)} check(s) FAILED:"))
    for description in failed:
        print(f"  - {description}")
    print("\nNow check by hand (see DEMO.md):\n"
          "  - python dev.py --open   then the background mesh turns slowly (else: turn on\n"
          "    Windows 'Animation effects' and reload)\n"
          "  - Menu > My memory > Reset to demo (Compare needs it), then Menu > Home\n"
          "  - Browser zoom 100%, notifications off, laptop charging\n"
          "  - Have a second tab with results.md, in case Wi-Fi or the projector misbehaves\n")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
