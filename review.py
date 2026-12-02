"""Start the review app:  py review.py   ->  http://127.0.0.1:5000

Final state as submitted:  py review.py --submitted   (30 applied, nothing pending; the decisions made on the live CRM copy)

Optional:  py review.py --rehearsal   shows the decisions in data/decisions.json (written by export_decisions.py) as a
hint on matching cards, for rehearsing a review. Off by default. Hints only: every approval is still your own click.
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
    ap.add_argument("--rehearsal", nargs="?", const=str(config.ROOT / "data" / "decisions.json"), default=None,
                    metavar="FILE", help="show earlier decisions (default file: data/decisions.json) as hints; off by default")
    ap.add_argument("--submitted", action="store_true",
                    help="open the final state as submitted: data/submitted.db (30 applied, nothing pending)")
    a = ap.parse_args()
    if a.submitted:
        a.db = str(config.ROOT / "data" / "submitted.db")
    reh = Rehearsal(a.rehearsal)
    if len(reh):
        print(f"Rehearsal: {len(reh)} earlier decisions loaded from {a.rehearsal} (hints only)")
    create_app(a.operator, a.db, rehearsal=reh).run(host="127.0.0.1", port=a.port)
