"""End-to-end against an in-process mock CRM: idempotent re-runs, guarded writes, convergence."""
import tempfile
import unittest
from pathlib import Path

from operators import bellhaven as op
from ownership_sync import apply as applier
from ownership_sync import pipeline
from ownership_sync.store import Store
from tests.helpers import locations, mock, start_mock


class EndToEnd(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv, cls.crm = start_mock()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def setUp(self):
        mock.reset()
        self.store = Store(Path(tempfile.mkdtemp()) / "t.db")
        self.sync = lambda: pipeline.run(op, self.crm, self.store, locations())

    def approve_all(self):
        for p in self.store.list(status="pending"):
            applier.apply(p, self.crm, self.store)

    def test_rerun_does_not_repropose(self):
        first = self.sync()
        self.assertGreater(first["new"], 0)
        second = self.sync()
        self.assertEqual((second["new"], second["already_known"]), (0, first["proposals"]))

    def test_rejected_and_applied_are_never_reproposed(self):
        self.sync()
        rows = self.store.list(status="pending")
        applier.reject(rows[0]["key"], self.store)
        applier.apply(rows[1], self.crm, self.store)
        again = self.sync()
        self.assertEqual(again["new"], 0)
        self.assertEqual(self.store.get(rows[0]["key"])["status"], "rejected")

    def test_approving_everything_converges_to_zero_proposals(self):
        self.sync()
        self.approve_all()
        self.assertTrue(self.store.counts().get("applied"))
        self.assertFalse(self.store.counts().get("blocked") or self.store.counts().get("failed"), self.store.counts())
        fresh = Store(Path(tempfile.mkdtemp()) / "fresh.db")             # a brand-new DB sees nothing left to fix
        self.assertEqual(pipeline.run(op, self.crm, fresh, locations())["proposals"], 0)

    def test_chow_end_state(self):
        self.sync()
        self.approve_all()
        accts = self.crm.list_accounts()
        by = {a["name"]: a for a in accts if a["parent_id"] != "" and a["account_id"].startswith("001") and "MOCK" not in a["account_id"]}
        tiffin = by["Bellhaven of Tiffin"]                                 # the ORIGINAL account (id has no MOCK prefix)
        self.assertNotEqual(tiffin["parent_id"], op.PARENT_ID)             # old account stays under Cedar Trail
        self.assertEqual(tiffin["lifetime_revenue"], 84000)
        self.assertEqual(tiffin["status"], "Active")                       # untouched: not marked duplicate/inactive
        new = self.crm.get_account(tiffin["chow_current_account"])
        self.assertEqual((new["parent_id"], new["name"]), (op.PARENT_ID, "Bellhaven of Tiffin"))
        self.assertEqual(self.crm.get_account(by["Bellhaven Crossings of Lima"]["account_id"])["parent_id"], op.PARENT_ID)

    def test_sop_guard_blocks_direct_reparent_of_billed_account(self):
        tiffin = next(a for a in self.crm.list_accounts() if a["name"] == "Bellhaven of Tiffin")
        bad = {"key": "x", "result": None, "guards": [{"type": "sop", "account_id": tiffin["account_id"], "mode": "direct"}],
               "actions": [{"op": "patch", "account_id": tiffin["account_id"], "fields": {"parent_id": op.PARENT_ID}}]}
        self.store.db.execute("INSERT INTO proposals(key,status) VALUES('x','pending')")
        status, res = applier.apply(bad, self.crm, self.store)
        self.assertEqual(status, "blocked")
        self.assertNotEqual(self.crm.get_account(tiffin["account_id"])["parent_id"], op.PARENT_ID)

    def test_stale_proposal_is_blocked_when_crm_changed(self):
        self.sync()
        p = next(r for r in self.store.list(status="pending") if r["type"] == "rename")
        acct = p["actions"][0]["account_id"]
        self.crm.patch_account(acct, {"name": "Changed by someone else"})
        status, res = applier.apply(p, self.crm, self.store)
        self.assertEqual(status, "blocked")
        self.assertEqual(self.crm.get_account(acct)["name"], "Changed by someone else")

    def test_never_links_account_to_itself(self):
        a = self.crm.list_accounts()[0]["account_id"]
        self.store.db.execute("INSERT INTO proposals(key,status) VALUES('y','pending')")
        status, _ = applier.apply({"key": "y", "result": None, "guards": [],
                                   "actions": [{"op": "patch", "account_id": a, "fields": {"duplicate_of_account": a}}]},
                                  self.crm, self.store)
        self.assertEqual(status, "blocked")

    def test_failed_create_resume_does_not_double_create(self):
        self.sync()
        p = next(r for r in self.store.list(status="pending") if r["type"] == "chow")
        before = len(self.crm.list_accounts())
        p["actions"][1]["fields"]["chow_current_account"] = "$new_id"
        real = self.crm.patch_account
        self.crm.patch_account = lambda *a, **k: (_ for _ in ()).throw(__import__("ownership_sync.crm", fromlist=["CrmError"]).CrmError(500, "boom"))
        status, res = applier.apply(p, self.crm, self.store)
        self.assertEqual(status, "failed")
        self.crm.patch_account = real
        status, res = applier.apply(self.store.get(p["key"]), self.crm, self.store)   # retry resumes
        self.assertEqual(status, "applied")
        self.assertEqual(len(self.crm.list_accounts()), before + 1)                     # exactly one new account


if __name__ == "__main__":
    unittest.main()
