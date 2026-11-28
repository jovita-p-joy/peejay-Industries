"""Runs the screen tests: starts the backend on a throw-away database, runs the tests, stops the backend.

    python scripts/run_e2e.py        (after:  cd frontend  and  npm install  once)
"""
import os, subprocess, sys, tempfile, time, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
db = Path(tempfile.mkdtemp()) / "e2e_test.db"
env = {**os.environ, "DATABASE_URL": f"sqlite:///{db.as_posix()}", "PEEJAY_ENV": "dev", "ADMIN_PASSWORD": "admin", "PEEJAY_NO_DOTENV": "1"}
env.pop("ADMIN_PASSWORD_HASH", None)
server = subprocess.Popen([sys.executable, "-m", "uvicorn", "main:app", "--port", "8000"], cwd=ROOT / "backend", env=env,
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
try:
    for _ in range(40):
        try:
            urllib.request.urlopen("http://127.0.0.1:8000/version", timeout=1); break
        except Exception:
            time.sleep(0.5)
    else:
        sys.exit("The backend did not start. Is port 8000 already in use?")
    code = subprocess.call(["npx", "vitest", "run"], cwd=ROOT / "frontend", shell=(os.name == "nt"))
finally:
    server.terminate()
sys.exit(code)
