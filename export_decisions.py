"""Write every decision with its reason to data/decisions.md (for the writeup) and data/decisions.json (for replay).

  py export_decisions.py [--operator bellhaven] [--db path/to.db]
"""
import argparse
import json

from ownership_sync import config
from ownership_sync.store import Store

ap = argparse.ArgumentParser()
ap.add_argument("--operator", default="bellhaven")
ap.add_argument("--db")
a = ap.parse_args()
db = a.db or config.default_db_path(a.operator)
rows = Store(db).decisions()
out = config.ROOT / "data"
out.mkdir(exist_ok=True)

(out / "decisions.json").write_text(json.dumps(
    [{"key": r["key"], "type": r["type"], "subject": r["subject"], "title": r["title"], "status": r["status"], "reason": r.get("reason") or "",
      "decided_at": r["decided_at"], "actions": r["actions"]} for r in rows], indent=1))

lines = ["| # | Decision | Type | Proposal | Reason |", "|---|---|---|---|---|"]
for i, r in enumerate(rows, 1):
    lines.append(f"| {i} | {r['status']} | {r['type']} | {r['title'].replace('|', '/')} | {(r.get('reason') or '').replace('|', '/')} |")
(out / "decisions.md").write_text("\n".join(lines) + "\n")
print(f"{len(rows)} decisions -> {out / 'decisions.md'} and {out / 'decisions.json'}  (db: {db})")
