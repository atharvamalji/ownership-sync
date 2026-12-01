"""SQLite store: proposals + decisions. This is what makes re-runs safe.

A proposal's key is a hash of (type, subject, actions). INSERT-OR-IGNORE on that key means a proposal that
was already decided (applied / rejected / blocked / failed) is never re-proposed or re-opened.

status: pending | applied | rejected | blocked | failed | superseded
  superseded = was pending, but the latest run no longer generates it (the world changed); revived if it returns.
"""
import datetime
import json
import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS proposals (
  key TEXT PRIMARY KEY, type TEXT, title TEXT, subject TEXT, risk TEXT,
  actions TEXT, changes TEXT, guards TEXT, evidence TEXT,
  status TEXT NOT NULL DEFAULT 'pending',
  created_at TEXT, last_seen_at TEXT, decided_at TEXT, result TEXT);
CREATE TABLE IF NOT EXISTS overrides (loc_key TEXT PRIMARY KEY, account_id TEXT, set_at TEXT);
CREATE TABLE IF NOT EXISTS kv (k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS runs (id INTEGER PRIMARY KEY AUTOINCREMENT, started_at TEXT, summary TEXT);
"""
JSON_COLS = ("actions", "changes", "guards", "evidence", "result")


def now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%SZ")


class Store:
    def __init__(self, path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(path), check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        if "reason" not in [r[1] for r in self.db.execute("PRAGMA table_info(proposals)")]:
            self.db.execute("ALTER TABLE proposals ADD COLUMN reason TEXT")      # the reviewer's stated reason for a decision
            self.db.commit()

    def _row(self, r):
        if r is None:
            return None
        d = dict(r)
        for c in JSON_COLS:
            d[c] = json.loads(d[c]) if d.get(c) else None
        return d

    def sync(self, proposals) -> dict:
        """Record a run's proposals. Never touches already-decided rows."""
        t, new, seen, revived = now(), 0, 0, 0
        keys = set()
        for p in proposals:
            keys.add(p.key)
            row = self.db.execute("SELECT status FROM proposals WHERE key=?", (p.key,)).fetchone()
            if row is None:
                self.db.execute(
                    "INSERT INTO proposals(key,type,title,subject,risk,actions,changes,guards,evidence,status,created_at,last_seen_at)"
                    " VALUES(?,?,?,?,?,?,?,?,?,'pending',?,?)",
                    (p.key, p.type, p.title, p.subject, p.risk, json.dumps(p.actions), json.dumps(p.changes),
                     json.dumps(p.guards), json.dumps(p.evidence), t, t))
                new += 1
            else:
                seen += 1
                if row["status"] == "superseded":
                    self.db.execute("UPDATE proposals SET status='pending' WHERE key=?", (p.key,))
                    revived += 1
                if row["status"] in ("pending", "superseded"):   # refresh evidence only while still undecided
                    self.db.execute("UPDATE proposals SET title=?, risk=?, evidence=?, changes=? WHERE key=?",
                                    (p.title, p.risk, json.dumps(p.evidence), json.dumps(p.changes), p.key))
                self.db.execute("UPDATE proposals SET last_seen_at=? WHERE key=?", (t, p.key))
        gone = [r["key"] for r in self.db.execute("SELECT key FROM proposals WHERE status='pending'") if r["key"] not in keys]
        for k in gone:
            self.db.execute("UPDATE proposals SET status='superseded' WHERE key=?", (k,))
        summary = {"proposals": len(keys), "new": new, "already_known": seen, "revived": revived, "superseded": len(gone)}
        self.db.execute("INSERT INTO runs(started_at, summary) VALUES(?,?)", (t, json.dumps(summary)))
        self.db.commit()
        return summary

    def list(self, status=None, type=None):
        q, args = "SELECT * FROM proposals WHERE 1=1", []
        if status:
            q += " AND status=?"; args.append(status)
        if type:
            q += " AND type=?"; args.append(type)
        return [self._row(r) for r in self.db.execute(q + " ORDER BY CASE risk WHEN 'review' THEN 0 ELSE 1 END, type, title", args)]

    def get(self, key):
        return self._row(self.db.execute("SELECT * FROM proposals WHERE key=?", (key,)).fetchone())

    def set_status(self, key, status, result=None):
        self.db.execute("UPDATE proposals SET status=?, decided_at=?, result=? WHERE key=?",
                        (status, now(), json.dumps(result) if result is not None else None, key))
        self.db.commit()

    def set_reason(self, key, reason):
        self.db.execute("UPDATE proposals SET reason=? WHERE key=?", (reason, key))
        self.db.commit()

    def decisions(self):
        """Every decided proposal with the reviewer's reason (the audit trail / writeup material)."""
        return [self._row(r) for r in self.db.execute(
            "SELECT * FROM proposals WHERE status IN ('applied','rejected','blocked','failed') ORDER BY decided_at, type")]

    def save_progress(self, key, result):
        self.db.execute("UPDATE proposals SET result=? WHERE key=?", (json.dumps(result), key))
        self.db.commit()

    # --- reviewer's survivor choice per location (survives re-runs) -------------------------------------
    def set_override(self, loc_key, account_id):
        self.db.execute("INSERT OR REPLACE INTO overrides VALUES(?,?,?)", (loc_key, account_id, now()))
        self.db.commit()

    def clear_override(self, loc_key):
        self.db.execute("DELETE FROM overrides WHERE loc_key=?", (loc_key,))
        self.db.commit()

    def overrides(self):
        return {r["loc_key"]: r["account_id"] for r in self.db.execute("SELECT * FROM overrides")}

    def by_group(self, group_key):
        return [self._row(r) for r in self.db.execute(
            "SELECT * FROM proposals WHERE json_extract(evidence,'$.group.key')=?", (group_key,))]

    def by_loc(self, loc_key):
        return [self._row(r) for r in self.db.execute(
            "SELECT * FROM proposals WHERE json_extract(evidence,'$.loc_key')=?", (loc_key,))]

    # --- last scraped locations, so a survivor swap can regenerate without re-scraping ------------------
    def set_locations(self, locations):
        self.db.execute("INSERT OR REPLACE INTO kv VALUES('locations',?)", (json.dumps(locations),))
        self.db.commit()

    def get_locations(self):
        r = self.db.execute("SELECT v FROM kv WHERE k='locations'").fetchone()
        return json.loads(r["v"]) if r else []

    def counts(self):
        return {r["status"]: r["n"] for r in self.db.execute("SELECT status, COUNT(*) n FROM proposals GROUP BY status")}
