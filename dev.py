"""Start MemoryMesh (backend + frontend) with one command.

    python dev.py            (add --open to open the browser when it's ready)

It first checks the usual demo-day problems (packages missing, port already
in use) and explains them in plain words. Then it starts:
  * the FastAPI backend   (api.py)  on http://127.0.0.1:8765
  * the React frontend    (web/)    on http://localhost:5173  <- open this one
and stops both when you press Ctrl+C.

On the first run it also installs the frontend's packages (npm install).
Change the ports with MEMORYMESH_API_PORT / MEMORYMESH_WEB_PORT if needed.
"""

import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import webbrowser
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


def check_python_packages(python: str) -> None:
    """Stop with a clear message if the backend's packages aren't installed."""
    result = subprocess.run([python, "-c", "import fastapi, uvicorn, dotenv"],
                            cwd=ROOT, capture_output=True)
    if result.returncode != 0:
        sys.exit("The Python packages aren't installed yet. Run this once, then try again:\n"
                 f'  "{python}" -m pip install -r requirements.txt')


def port_is_free(port: int) -> bool:
    """True if nothing is listening on this port yet."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        try:
            probe.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def wait_until_up(url: str, process: subprocess.Popen, seconds: int) -> bool:
    """Wait until `url` answers (True), or the process dies / time runs out (False)."""
    deadline = time.time() + seconds
    while time.time() < deadline:
        if process.poll() is not None:
            return False  # it crashed; its own error message is already on screen
        try:
            with urllib.request.urlopen(url, timeout=2):
                return True
        except (urllib.error.URLError, OSError):
            time.sleep(0.5)
    print(f"Timed out waiting for {url}")
    return False


def main() -> None:
    """Check, install if needed, start both servers, and wait until Ctrl+C."""
    npm = find_npm()
    python = find_python()
    env = os.environ.copy()
    env["MEMORYMESH_API_PORT"] = API_PORT  # vite.config.js reads this to reach the API
    env["PATH"] = str(Path(npm).parent) + os.pathsep + env.get("PATH", "")  # so npm finds node

    # Pre-flight checks: catch the usual demo-day problems BEFORE starting anything.
    check_python_packages(python)
    for port, what in ((API_PORT, "MEMORYMESH_API_PORT"), (WEB_PORT, "MEMORYMESH_WEB_PORT")):
        if not port_is_free(int(port)):
            sys.exit(f"Port {port} is already in use. Is MemoryMesh already running in another window?\n"
                     f"Close it, or pick another port, e.g.  $env:{what}='{int(port) + 1}'")

    if not (WEB / "node_modules").exists():
        print("Installing frontend packages (first run only)...")
        subprocess.run([npm, "install", "--no-fund", "--no-audit"], cwd=WEB, env=env, check=True)

    backend = subprocess.Popen(
        [python, "-m", "uvicorn", "api:app", "--host", "127.0.0.1", "--port", API_PORT],
        cwd=ROOT, env=env,
    )
    frontend = subprocess.Popen(
        [npm, "run", "dev", "--", "--port", WEB_PORT, "--strictPort"],
        cwd=WEB, env=env,
    )

    try:
        # Only say "ready" once both servers really answer.
        api_ok = wait_until_up(f"http://127.0.0.1:{API_PORT}/stats", backend, seconds=30)
        web_ok = wait_until_up(f"http://localhost:{WEB_PORT}/", frontend, seconds=60)
        if not (api_ok and web_ok):
            print("MemoryMesh could not start (see the messages above).")
            return
        # Plain ASCII only: some Windows consoles can't print emoji.
        print(
            "\n  MemoryMesh is READY\n"
            f"     App:      http://localhost:{WEB_PORT}\n"
            f"     API docs: http://127.0.0.1:{API_PORT}/docs\n"
            "     Press Ctrl+C to stop both.\n",
            flush=True,
        )
        if "--open" in sys.argv:
            webbrowser.open(f"http://localhost:{WEB_PORT}")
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
