"""Facility groups: related cards are approved/rejected together, in a safe order, stopping at the first problem."""
import tempfile
import unittest
from pathlib import Path

from operators import bellhaven as op
from ownership_sync import pipeline
from ownership_sync.store import Store
from ownership_sync.web.app import create_app
from tests.helpers import locations, mock, start_mock

KETTERING = next(l for l in locations() if l.name == "Bellhaven of Kettering").url


class Groups(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv, cls.crm = start_mock(4014)

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def setUp(self):
        mock.reset()
        self.db = Path(tempfile.mkdtemp()) / "g.db"
        self.store = Store(self.db)
        pipeline.run(op, self.crm, self.store, locations())
        self.client = create_app("bellhaven", self.db, self.crm).test_client()

    def group(self, action, key=KETTERING):
        return self.client.post(f"/api/group/{action}", json={"group_key": key, "reason": "test decision"})

    def test_every_proposal_belongs_to_a_facility_group(self):
        rows = self.store.list(status="pending")
        self.assertTrue(rows and all(r["evidence"]["group"]["key"] and r["evidence"]["group"]["label"] for r in rows))

    def test_kettering_is_one_group_of_three_cards(self):
        cards = [r for r in self.store.list(status="pending") if r["evidence"]["group"]["key"] == KETTERING]
        self.assertEqual(sorted(r["type"] for r in cards), ["duplicate", "rename", "reparent"])

    def test_approve_all_applies_every_card_in_a_safe_order(self):
        r = self.group("approve").get_json()
        self.assertTrue(r["ok"])
        self.assertEqual([x["status"] for x in r["results"]], ["applied"] * 3)
        self.assertEqual([x["title"].split(":")[0].split(" ")[0] for x in r["results"]][0], "Kettering")   # duplicate first
        by = {a["account_id"]: a for a in self.crm.list_accounts()}
        keep, stray = by["001WR41PYNWXCAE2X4"], by["0016KTS1UAWBRXS09J"]          # Care Centre (kept), Nursing & Rehab (retired)
        self.assertEqual((keep["name"], keep["parent_id"]), ("Bellhaven of Kettering", op.PARENT_ID))
        self.assertEqual((stray["status"], stray["duplicate_of_account"]), ("Inactive", keep["account_id"]))

    def test_approve_all_stops_at_the_first_problem_and_leaves_the_rest_pending(self):
        self.crm.patch_account("0016KTS1UAWBRXS09J", {"status": "Needs Review"})   # someone changed the stray: its guard will fail
        r = self.group("approve").get_json()
        self.assertFalse(r["ok"])
        self.assertEqual(r["results"][0]["status"], "blocked")
        self.assertEqual(r["skipped"], 2)
        open_cards = [c for c in self.store.list(status="pending") if c["evidence"]["group"]["key"] == KETTERING]
        self.assertEqual(len(open_cards), 2)                                         # nothing past the problem was written
        self.assertEqual(self.crm.get_account("001WR41PYNWXCAE2X4")["parent_id"], "001FJZYHR7MLFMNPLL")  # still Harborview

    def test_reject_all_rejects_every_open_card_of_the_facility_only(self):
        before = len(self.store.list(status="pending"))
        r = self.group("reject").get_json()
        self.assertTrue(r["ok"])
        self.assertEqual(len(self.store.list(status="pending")), before - 3)
        self.assertEqual(len(self.store.list(status="rejected")), 3)

    def test_unknown_group_and_bad_action(self):
        self.assertEqual(self.group("approve", "nope").status_code, 404)
        self.assertEqual(self.client.post("/api/group/delete", json={"group_key": KETTERING, "reason": "test decision"}).status_code, 400)

    def test_decided_cards_are_not_touched_again(self):
        self.group("approve")
        again = self.group("approve")
        self.assertEqual(again.status_code, 404)                                     # nothing open any more


if __name__ == "__main__":
    unittest.main()
