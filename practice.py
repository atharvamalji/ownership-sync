"""Practice environment for rehearsing the demo video. Safe by construction: it always uses a throwaway mock CRM, never the
real one (it overrides CRM_BASE/CRM_TOKEN even if your .env points at the live CRM).

  py practice.py          start fresh: a pristine mock CRM on :4019 + a review app on :5001 with 30 pending proposals
  py practice.py reset    same (back to the beginning, for another take)
  py practice.py stop     stop both and remove the practice database

Your main mock (:4010) and app (:5000) are never touched. Rehearsal hints are shown (from data/decisions.json, if it exists).
"""
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PIDS, DB = ROOT / "data" / "practice.pids", ROOT / "data" / "practice.db"
FLAGS = (subprocess.CREATE_NO_WINDOW | subprocess.DETACHED_PROCESS) if os.name == "nt" else 0   # keep running after this script exits
ENV = {**os.environ, "PORT": "4019", "CRM_BASE": "http://127.0.0.1:4019/api/v1", "CRM_TOKEN": "local-test-token"}


def stop():
    if PIDS.exists():
        for pid in PIDS.read_text().split():
            if os.name == "nt":
                subprocess.run(["taskkill", "/T", "/F", "/PID", pid], capture_output=True)      # exact PIDs we started, nothing else
            else:
                try:
                    os.kill(int(pid), 15)
                except OSError:
                    pass
        PIDS.unlink()
    DB.unlink(missing_ok=True)


def start():
    stop()
    quiet = dict(env=ENV, creationflags=FLAGS, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    mock = subprocess.Popen([sys.executable, str(ROOT / "local-crm" / "mock_server.py")], **quiet)
    time.sleep(2)
    subprocess.run([sys.executable, str(ROOT / "sync.py"), "--db", str(DB)], env=ENV, check=True)   # records proposals locally only
    app = subprocess.Popen([sys.executable, str(ROOT / "review.py"), "--port", "5001", "--db", str(DB), "--rehearsal"], **quiet)
    PIDS.write_text(f"{mock.pid}\n{app.pid}\n")
    time.sleep(3)
    print("\nPractice ready:  http://127.0.0.1:5001   (throwaway mock CRM on :4019)")
    print("Another take:    py practice.py reset      Finished:  py practice.py stop")


if __name__ == "__main__":
    action = sys.argv[1] if len(sys.argv) > 1 else "start"
    if action == "stop":
        stop()
        print("practice environment stopped")
    elif action in ("start", "reset"):
        start()
    else:
        sys.exit(__doc__)
