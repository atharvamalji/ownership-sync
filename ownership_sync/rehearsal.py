"""Rehearsal: decisions made on the mock, shown as a HINT (never an action) when the same proposals appear on the live CRM.

Loaded from the file `export_decisions.py` writes (data/decisions.json). A hint is attached to a still-open proposal by
its key, or, when the key differs only because the proposal was regenerated, by (type, subject). It carries the earlier
decision and reason, and whether the writes are the same. The reviewer still approves or rejects every card themselves.
"""
import json
import re
from pathlib import Path

_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


def _norm(actions):
    """Writes compared ignoring dates (a note that says 2026-12-01 and one that says {today} are the same write)."""
    return _DATE.sub("{today}", json.dumps(actions, sort_keys=True))


class Rehearsal:
    def __init__(self, path=None):
        self.by_key, self.by_subject = {}, {}
        if path and Path(path).exists():
            for e in json.loads(Path(path).read_text(encoding="utf-8")):
                if e.get("status") not in ("applied", "rejected"):
                    continue                                   # only real decisions are a useful hint
                self.by_key[e["key"]] = e
                if e.get("subject"):
                    self.by_subject[(e["type"], e["subject"])] = e

    def __len__(self):
        return len(self.by_key)

    def hint_for(self, row):
        e, how = self.by_key.get(row["key"]), "key"
        if e is None:
            e, how = self.by_subject.get((row["type"], row["subject"])), "subject"
        if e is None:
            return None
        return {"decision": e["status"], "reason": e.get("reason") or "", "matched_by": how,
                "same_writes": _norm(e.get("actions")) == _norm(row["actions"])}

    def attach(self, rows):
        for r in rows:
            if r["status"] in ("pending", "failed"):
                h = self.hint_for(r)
                if h:
                    r["rehearsal"] = h
        return rows
