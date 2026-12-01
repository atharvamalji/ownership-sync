"""A reason is mandatory to approve or reject, enforced on the server (the UI button state is only a convenience)."""
import tempfile
import unittest
from pathlib import Path

from operators import bellhaven as op
from ownership_sync import pipeline
from ownership_sync.store import Store
from ownership_sync.web.app import create_app
from tests.helpers import locations, mock, start_mock

KETTERING = next(l for l in locations() if l.name == "Bellhaven of Kettering").url


class Reasons(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv, cls.crm = start_mock(4016)

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def setUp(self):
        mock.reset()
        self.db = Path(tempfile.mkdtemp()) / "r.db"
        self.store = Store(self.db)
        pipeline.run(op, self.crm, self.store, locations())
        self.client = create_app("bellhaven", self.db, self.crm).test_client()
        self.rename = next(r for r in self.store.list(status="pending") if r["type"] == "rename")
        self.acct = self.rename["actions"][0]["account_id"]

    def approve(self, reason=None):
        return self.client.post(f"/api/approve/{self.rename['key']}", json={} if reason is None else {"reason": reason})

    def test_approve_without_a_reason_is_refused_and_writes_nothing(self):
        before = self.crm.get_account(self.acct)["name"]
        r = self.approve()
        self.assertEqual(r.status_code, 422)
        self.assertFalse(r.get_json()["ok"])
        self.assertEqual(self.crm.get_account(self.acct)["name"], before)
        self.assertEqual(self.store.get(self.rename["key"])["status"], "pending")

    def test_blank_or_too_short_reasons_do_not_count(self):
        for bad in ("", "   ", "ok"):
            self.assertEqual(self.approve(bad).status_code, 422, repr(bad))

    def test_reject_also_needs_a_reason(self):
        r = self.client.post(f"/api/reject/{self.rename['key']}", json={})
        self.assertEqual(r.status_code, 422)
        self.assertEqual(self.store.get(self.rename["key"])["status"], "pending")

    def test_a_reason_is_stored_with_the_decision_and_exposed_by_the_api(self):
        self.assertEqual(self.approve("  Website name is the source of truth  ").status_code, 200)
        row = self.store.get(self.rename["key"])
        self.assertEqual((row["status"], row["reason"]), ("applied", "Website name is the source of truth"))
        listed = self.client.get("/api/proposals?status=applied").get_json()
        self.assertEqual(listed[0]["reason"], "Website name is the source of truth")

    def test_rejection_reason_is_stored(self):
        self.client.post(f"/api/reject/{self.rename['key']}", json={"reason": "Not sure it is the same facility"})
        self.assertEqual(self.store.get(self.rename["key"])["reason"], "Not sure it is the same facility")

    def test_reopen_needs_no_reason(self):
        self.client.post(f"/api/reject/{self.rename['key']}", json={"reason": "changed my mind soon"})
        r = self.client.post(f"/api/reopen/{self.rename['key']}", json={})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.get_json()["ok"])

    def test_group_and_bulk_require_a_reason_too(self):
        g = self.client.post("/api/group/approve", json={"group_key": KETTERING})
        self.assertEqual(g.status_code, 422)
        b = self.client.post("/api/bulk", json={"action": "approve", "keys": [self.rename["key"]]})
        self.assertEqual(b.status_code, 422)
        self.assertEqual(self.store.get(self.rename["key"])["status"], "pending")

    def test_group_reason_is_recorded_on_every_card(self):
        r = self.client.post("/api/group/approve", json={"group_key": KETTERING, "reason": "Takeover: Harborview to Bellhaven"})
        self.assertTrue(r.get_json()["ok"])
        cards = [x for x in self.store.list(status="applied") if x["evidence"]["group"]["key"] == KETTERING]
        self.assertEqual(len(cards), 3)
        self.assertTrue(all(c["reason"] == "Takeover: Harborview to Bellhaven" for c in cards))

    def test_export_lists_every_decision_with_its_reason(self):
        self.approve("Website name is the source of truth")
        rows = self.client.get("/api/export").get_json()
        self.assertEqual([(r["status"], r["reason"]) for r in rows], [("applied", "Website name is the source of truth")])

    def test_old_databases_are_migrated_in_place(self):
        import sqlite3
        p = Path(tempfile.mkdtemp()) / "old.db"
        db = sqlite3.connect(p)
        db.executescript("CREATE TABLE proposals (key TEXT PRIMARY KEY, type TEXT, title TEXT, subject TEXT, risk TEXT, "
                         "actions TEXT, changes TEXT, guards TEXT, evidence TEXT, status TEXT NOT NULL DEFAULT 'pending', "
                         "created_at TEXT, last_seen_at TEXT, decided_at TEXT, result TEXT);")
        db.commit(); db.close()
        s = Store(p)                                                   # must add the column without losing the table
        self.assertIn("reason", [r[1] for r in s.db.execute("PRAGMA table_info(proposals)")])


    # --- editing a reason after the decision
    def test_reason_of_a_decided_card_can_be_added_or_corrected(self):
        self.approve("first version of the reason")
        r = self.client.post(f"/api/reason/{self.rename['key']}", json={"reason": "Corrected: website name is the source of truth"})
        self.assertTrue(r.get_json()["ok"])
        self.assertEqual(self.store.get(self.rename["key"])["reason"], "Corrected: website name is the source of truth")
        self.assertEqual(self.store.get(self.rename["key"])["status"], "applied")          # the decision itself is untouched

    def test_cannot_edit_the_reason_of_an_undecided_card_or_with_a_blank_one(self):
        self.assertEqual(self.client.post(f"/api/reason/{self.rename['key']}", json={"reason": "long enough reason"}).status_code, 409)
        self.approve("a proper reason here")
        self.assertEqual(self.client.post(f"/api/reason/{self.rename['key']}", json={"reason": " "}).status_code, 422)


if __name__ == "__main__":
    unittest.main()
