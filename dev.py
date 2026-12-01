"""Start MemoryMesh (backend + frontend) with one command.

    python dev.py

It starts:
  * the FastAPI backend   (api.py)  on http://127.0.0.1:8765
  * the React frontend    (web/)    on http://localhost:5173  <- open this one
and stops both when you press Ctrl+C.

On the first run it also installs the frontend's packages (npm install).
Change the ports with MEMORYMESH_API_PORT / MEMORYMESH_WEB_PORT if needed.
"""

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "web"
API_PORT = os.getenv("MEMORYMESH_API_PORT", "8765")
WEB_PORT = os.getenv("MEMORYMESH_WEB_PORT") or os.getenv("PORT") or "5173"


def find_python() -> str:
    """Prefer the project's virtual environment, so the right packages are used."""
    venv_python = ROOT / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    return str(venv_python) if venv_python.exists() else sys.executable


def find_npm() -> str:
    """Find npm, even if Node.js was installed after this terminal was opened."""
    npm = shutil.which("npm")
    if npm:
        return npm
    for folder in (r"C:\Program Files\nodejs", r"C:\Program Files (x86)\nodejs"):
        candidate = Path(folder) / "npm.cmd"
        if candidate.exists():
            return str(candidate)
    sys.exit("Node.js was not found. Install it from https://nodejs.org and run this again.")


def stop(process: subprocess.Popen) -> None:
    """Stop a process AND everything it started (npm starts node, for example)."""
    if process.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True)
    else:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()


def main() -> None:
    """Install if needed, start both servers, and wait until Ctrl+C."""
    npm = find_npm()
    env = os.environ.copy()
    env["MEMORYMESH_API_PORT"] = API_PORT  # vite.config.js reads this to reach the API
    env["PATH"] = str(Path(npm).parent) + os.pathsep + env.get("PATH", "")  # so npm finds node

    if not (WEB / "node_modules").exists():
        print("Installing frontend packages (first run only)...")
        subprocess.run([npm, "install", "--no-fund", "--no-audit"], cwd=WEB, env=env, check=True)

    backend = subprocess.Popen(
        [find_python(), "-m", "uvicorn", "api:app", "--host", "127.0.0.1", "--port", API_PORT],
        cwd=ROOT, env=env,
    )
    frontend = subprocess.Popen(
        [npm, "run", "dev", "--", "--port", WEB_PORT, "--strictPort"],
        cwd=WEB, env=env,
    )

    try:
        # Plain ASCII only: some Windows consoles can't print emoji.
        print(
            "\n  MemoryMesh is starting\n"
            f"     App:      http://localhost:{WEB_PORT}\n"
            f"     API docs: http://127.0.0.1:{API_PORT}/docs\n"
            "     Press Ctrl+C to stop both.\n",
            flush=True,
        )
        # Keep running until one of them stops (or Ctrl+C).
        while backend.poll() is None and frontend.poll() is None:
            time.sleep(0.5)
        print("One of the servers stopped; shutting down the other.")
    except KeyboardInterrupt:
        print("\nStopping MemoryMesh...")
    finally:
        stop(frontend)
        stop(backend)


if __name__ == "__main__":
    main()
