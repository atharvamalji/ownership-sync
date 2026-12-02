"""Start the review app:  py review.py   ->  http://127.0.0.1:5000

If data/decisions.json exists (written by export_decisions.py after a run on the mock), its decisions are shown as a
"Rehearsal" hint on matching cards. They are hints only: every approval is still your own click.
"""
import argparse

from ownership_sync import config
from ownership_sync.rehearsal import Rehearsal
from ownership_sync.web.app import create_app

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--operator", default="bellhaven")
    ap.add_argument("--db")
    ap.add_argument("--port", type=int, default=5000)
    ap.add_argument("--rehearsal", default=str(config.ROOT / "data" / "decisions.json"), help="decisions file to show as hints")
    ap.add_argument("--no-rehearsal", action="store_true")
    a = ap.parse_args()
    reh = Rehearsal(None if a.no_rehearsal else a.rehearsal)
    if len(reh):
        print(f"Rehearsal: {len(reh)} earlier decisions loaded from {a.rehearsal} (hints only)")
    create_app(a.operator, a.db, rehearsal=reh).run(host="127.0.0.1", port=a.port)
