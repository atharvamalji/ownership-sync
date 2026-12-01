"""Reviewer survivor swap: works for any number of accounts at an address (Monroe has three)."""
import tempfile
import unittest
from pathlib import Path

from operators import bellhaven as op
from ownership_sync import pipeline
from ownership_sync.pipeline import generate
from ownership_sync.store import Store
from ownership_sync.web.app import create_app
from tests.helpers import locations, mock, snapshot_accounts, start_mock


def monroe_loc():
    return next(l for l in locations() if l.name == "Bellhaven Gardens of Monroe")


class SwapOffline(unittest.TestCase):
    def test_override_picks_survivor_among_three(self):
        accts = snapshot_accounts()
        cedar = next(a for a in accts if a["name"] == "Cedar Trail of Monroe")
        loc = monroe_loc()
        m = next(m for m in generate(op, accts, locations(), {loc.url: cedar["account_id"]})[0] if m.location.name == loc.name)
        self.assertEqual(m.survivor["account_id"], cedar["account_id"])
        self.assertEqual(len(m.others), 2)                                   # the other two at the address
        self.assertIn("chosen by the reviewer", m.reason)

    def test_no_override_keeps_default_and_unknown_override_is_ignored(self):
        accts = snapshot_accounts()
        default = next(m for m in generate(op, accts, locations())[0] if m.location.name == monroe_loc().name)
        bogus = next(m for m in generate(op, accts, locations(), {monroe_loc().url: "NOPE"})[0] if m.location.name == monroe_loc().name)
        self.assertEqual(default.survivor["account_id"], bogus.survivor["account_id"])


class SwapApp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv, cls.crm = start_mock(4013)

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def setUp(self):
        mock.reset()
        self.db = Path(tempfile.mkdtemp()) / "s.db"
        self.store = Store(self.db)
        pipeline.run(op, self.crm, self.store, locations())
        self.client = create_app("bellhaven", self.db, self.crm).test_client()
        self.initial = {r['key'] for r in self.store.list(status='pending')}
        self.cedar = next(a for a in self.crm.list_accounts() if a["name"] == "Cedar Trail of Monroe")["account_id"]

    def swap(self, account_id):
        return self.client.post("/api/survivor", json={"loc_key": monroe_loc().url, "account_id": account_id})

    def test_swap_regenerates_cards_and_is_remembered_across_runs(self):
        r = self.swap(self.cedar)
        self.assertTrue(r.get_json()["ok"])
        dups = [p for p in self.store.list(status="pending") if p["type"] == "duplicate" and "Monroe" in p["title"]]
        self.assertEqual(len(dups), 2)
        self.assertTrue(all(p["actions"][0]["fields"]["duplicate_of_account"] == self.cedar for p in dups))
        again = pipeline.run(op, self.crm, self.store, locations())         # the daily job must keep the choice
        self.assertEqual(again["new"], 0)

    def test_swap_refused_after_a_write_for_that_address(self):
        d = next(p for p in self.store.list(status="pending") if p["type"] == "duplicate" and "Monroe" in p["title"])
        self.client.post(f"/api/approve/{d['key']}", json={"reason": "test decision"})
        self.assertEqual(self.swap(self.cedar).status_code, 409)

    def test_swap_to_account_not_at_address_is_rejected(self):
        other = next(a for a in self.crm.list_accounts() if a["name"] == "Bellhaven of Marion")["account_id"]
        self.assertEqual(self.swap(other).status_code, 422)

    def pending_keys(self):
        return {r["key"] for r in self.store.list(status="pending")}

    def test_dry_run_honours_saved_overrides_like_a_real_sync(self):
        self.swap(self.cedar)
        dry = {p.key for p in pipeline.dry_run(op, self.crm, self.store, locations())}
        self.assertEqual(dry, self.pending_keys())                      # same answer as the stored queue

    def test_use_default_clears_the_override_and_restores_the_original_cards(self):
        self.swap(self.cedar)
        self.assertEqual(len(self.store.overrides()), 1)
        r = self.swap(pipeline.DEFAULT)
        self.assertTrue(r.get_json()["ok"])
        self.assertEqual(self.store.overrides(), {})                    # really cleared, not just set to the default account
        self.assertEqual(self.pending_keys(), self.initial)

    def test_active_override_is_visible_in_the_evidence(self):
        def flag():
            d = next(p for p in self.store.list(status="pending") if p["type"] == "duplicate" and "Monroe" in p["title"])
            return d["evidence"]["survivor_overridden"]
        self.assertFalse(flag())
        self.swap(self.cedar)
        self.assertTrue(flag())
        self.swap(pipeline.DEFAULT)
        self.assertFalse(flag())

    def test_preview_reports_the_effect_and_writes_nothing(self):
        pc = next(l for l in locations() if l.name == "Bellhaven of Port Clinton")
        harborview = next(a for a in self.crm.list_accounts() if a["name"].startswith("Harborview Nursing"))["account_id"]
        r = self.client.post("/api/survivor/preview", json={"loc_key": pc.url, "account_id": harborview}).get_json()
        self.assertEqual((r["before"], r["after"]), (1, 3))             # the Port Clinton case: 1 card becomes 3
        self.assertEqual(self.store.overrides(), {})                    # preview changed nothing
        self.assertEqual(self.pending_keys(), self.initial)

    def test_preview_of_unknown_account_is_rejected(self):
        r = self.client.post("/api/survivor/preview", json={"loc_key": monroe_loc().url, "account_id": "NOPE"})
        self.assertEqual(r.status_code, 422)


if __name__ == "__main__":
    unittest.main()
