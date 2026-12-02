"""Rehearsal hints: what was decided on the mock is SHOWN on the matching live card; it never decides anything."""
import json
import tempfile
import unittest
from pathlib import Path

from operators import bellhaven as op
from ownership_sync import pipeline
from ownership_sync.rehearsal import Rehearsal
from ownership_sync.store import Store
from ownership_sync.web.app import create_app
from tests.helpers import locations, mock, start_mock


class Hints(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv, cls.crm = start_mock(4018)

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def setUp(self):
        mock.reset()
        tmp = Path(tempfile.mkdtemp())
        self.store = Store(tmp / "h.db")
        pipeline.run(op, self.crm, self.store, locations())
        self.pending = self.store.list(status="pending")
        self.tmp = tmp

    def client(self, entries):
        f = self.tmp / "decisions.json"
        f.write_text(json.dumps(entries))
        self.reh = Rehearsal(f)
        return create_app("bellhaven", self.tmp / "h.db", self.crm, rehearsal=self.reh).test_client()

    def entry(self, row, status="applied", **kw):
        e = {"key": row["key"], "type": row["type"], "subject": row["subject"], "title": row["title"], "status": status,
             "reason": "rehearsed reason", "actions": row["actions"]}
        e.update(kw)
        return e

    def hint_of(self, client, row):
        rows = client.get("/api/proposals?status=pending").get_json()
        return next(r for r in rows if r["key"] == row["key"]).get("rehearsal")

    def test_exact_key_gives_a_hint_with_the_earlier_decision_and_reason(self):
        row = next(r for r in self.pending if r["type"] == "rename")
        h = self.hint_of(self.client([self.entry(row)]), row)
        self.assertEqual((h["decision"], h["reason"], h["matched_by"], h["same_writes"]), ("applied", "rehearsed reason", "key", True))

    def test_regenerated_card_matches_by_type_and_subject_and_ignores_the_date(self):
        row = next(r for r in self.pending if r["type"] == "create")
        old = json.loads(json.dumps(row["actions"]).replace("{today}", "2026-11-30"))       # as it was stored before the date fix
        h = self.hint_of(self.client([self.entry(row, key="an-old-key", actions=old)]), row)
        self.assertEqual((h["matched_by"], h["same_writes"]), ("subject", True))

    def test_different_writes_are_called_out(self):
        row = next(r for r in self.pending if r["type"] == "rename")
        other = [{"op": "patch", "account_id": row["actions"][0]["account_id"], "fields": {"name": "A Different Name"}}]
        h = self.hint_of(self.client([self.entry(row, key="other-key", actions=other)]), row)
        self.assertEqual((h["matched_by"], h["same_writes"]), ("subject", False))

    def test_a_rejection_is_shown_as_a_rejection(self):
        row = next(r for r in self.pending if r["type"] == "duplicate")
        h = self.hint_of(self.client([self.entry(row, status="rejected", reason="not sure")]), row)
        self.assertEqual((h["decision"], h["reason"]), ("rejected", "not sure"))

    def test_only_real_decisions_count(self):
        row = next(r for r in self.pending if r["type"] == "rename")
        c = self.client([self.entry(row, status="pending"), self.entry(row, status="superseded", key="x")])
        self.assertIsNone(self.hint_of(c, row))
        self.assertEqual(len(self.reh), 0)

    def test_hints_never_change_anything(self):
        row = next(r for r in self.pending if r["type"] == "rename")
        before = {a["account_id"]: a for a in self.crm.list_accounts()}
        c = self.client([self.entry(row)])
        c.get("/api/proposals?status=pending")
        self.assertEqual(self.store.counts(), {"pending": len(self.pending)})            # nothing decided
        self.assertEqual({a["account_id"]: a for a in self.crm.list_accounts()}, before)  # nothing written
        self.assertEqual(c.get("/api/summary").get_json()["rehearsal"], 1)

    def test_a_decided_card_no_longer_carries_a_hint_and_the_reason_rule_still_applies(self):
        row = next(r for r in self.pending if r["type"] == "rename")
        c = self.client([self.entry(row)])
        self.assertEqual(c.post(f"/api/approve/{row['key']}", json={}).status_code, 422)   # a hint is not a reason
        c.post(f"/api/approve/{row['key']}", json={"reason": "my own reason here"})
        applied = c.get("/api/proposals?status=applied").get_json()
        self.assertTrue(applied and all("rehearsal" not in r for r in applied))

    def test_missing_or_absent_file_means_no_hints_and_no_crash(self):
        for r in (Rehearsal(), Rehearsal(self.tmp / "nope.json")):
            self.assertEqual(len(r), 0)
        c = create_app("bellhaven", self.tmp / "h.db", self.crm).test_client()
        rows = c.get("/api/proposals?status=pending").get_json()
        self.assertTrue(rows and all("rehearsal" not in r for r in rows))


if __name__ == "__main__":
    unittest.main()
