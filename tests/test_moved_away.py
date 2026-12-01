"""The 'moved away' rule: gone from the website + another parent holds the same address."""
import tempfile
import unittest
from pathlib import Path

from operators import bellhaven as op
from ownership_sync import apply as applier
from ownership_sync import pipeline
from ownership_sync.models import Location
from ownership_sync.pipeline import generate
from ownership_sync.store import Store
from tests.helpers import locations, mock, start_mock


def acct(**kw):
    base = dict(account_id="X", name="Old Place", parent_id=op.PARENT_ID, parent_name="Bellhaven Senior Living (Parent Account)",
                billing_street="9 Elm St", billing_city="Town", billing_state="OH", billing_zip="11111", care_type="",
                status="Active", phone="", lifetime_revenue=0, outstanding_ar=0, chow_current_account="",
                duplicate_of_account="", note="", created_by_candidate=False, updated_at="")
    base.update(kw)
    return base


PARENTS = [acct(account_id=op.PARENT_ID, name="Bellhaven Senior Living (Parent Account)", parent_id="", parent_name="",
                billing_street="", billing_zip=""),
           acct(account_id="P2", name="NewOwner Group (Parent Account)", parent_id="", parent_name="",
                billing_street="", billing_zip="")]
OWNER = acct(account_id="OWN", name="NewOwner Care of Town", parent_id="P2", parent_name="NewOwner Group (Parent Account)")
PADDING = [Location(name=f"Filler {i}", street=f"{i} Filler Rd", city="Elsewhere", state="PA", zip="22222", url=f"http://x/{i}")
           for i in range(25)]


def props_for(accounts):
    return generate(op, PARENTS + accounts, PADDING, None, None)[1]


class MovedAway(unittest.TestCase):
    def test_billing_history_gives_a_chow_link_only(self):
        ps = [p for p in props_for([acct(lifetime_revenue=100, outstanding_ar=50), OWNER]) if p.subject == "X"]
        self.assertEqual([p.type for p in ps], ["chow_link"])
        self.assertEqual(ps[0].actions[0]["fields"], {"chow_current_account": "OWN"})

    def test_no_billing_history_retires_it_as_a_duplicate_of_the_new_owners_account(self):
        ps = [p for p in props_for([acct(), OWNER]) if p.subject == "X"]
        self.assertEqual([p.type for p in ps], ["retire"])
        self.assertEqual(ps[0].actions[0]["fields"], {"duplicate_of_account": "OWN", "status": "Inactive"})
        self.assertEqual(ps[0].risk, "review")

    def test_revenue_only_is_retired_but_with_an_extra_billing_note(self):
        p = next(p for p in props_for([acct(lifetime_revenue=500), OWNER]) if p.subject == "X")
        self.assertEqual(p.type, "retire")
        self.assertTrue(any("billing history" in n for n in p.evidence["review_notes"]))

    def test_same_city_but_different_address_is_not_a_new_owner(self):
        other = acct(account_id="OWN", parent_id="P2", billing_street="500 Other Rd")
        self.assertEqual([p.type for p in props_for([acct(), other]) if p.subject == "X"], ["stale"])

    def test_same_address_under_the_same_parent_is_not_a_new_owner(self):
        twin = acct(account_id="TWIN", name="Twin")
        self.assertNotIn("retire", [p.type for p in props_for([acct(), twin])])

    def test_settled_accounts_are_not_proposed_again(self):
        linked = acct(lifetime_revenue=100, outstanding_ar=50, chow_current_account="OWN")
        self.assertEqual([p for p in props_for([linked, OWNER]) if p.subject == "X"], [])
        retired = acct(status="Inactive", duplicate_of_account="OWN")
        self.assertEqual([p for p in props_for([retired, OWNER]) if p.subject == "X"], [])


class MovedAwayEndToEnd(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv, cls.crm = start_mock(4017)

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def test_applying_the_chow_link_changes_only_that_one_field_and_converges(self):
        mock.reset()
        before = {a["account_id"]: a for a in self.crm.list_accounts()}["001SXSF4ELF0Z2LGDM"]
        store = Store(Path(tempfile.mkdtemp()) / "m.db")
        pipeline.run(op, self.crm, store, locations())
        row = next(r for r in store.list(status="pending") if r["type"] == "chow_link")
        self.assertEqual(applier.apply(row, self.crm, store)[0], "applied")
        after = self.crm.get_account("001SXSF4ELF0Z2LGDM")
        changed = {k for k in before if before[k] != after[k] and k != "updated_at"}
        self.assertEqual(changed, {"chow_current_account"})                  # parent, status, note, billing all untouched
        self.assertEqual(after["chow_current_account"], "0017JP8Z1UQ763BVK3")
        again = Store(Path(tempfile.mkdtemp()) / "m2.db")
        self.assertFalse([p for p in pipeline.dry_run(op, self.crm, again, locations())
                          if p.subject == "001SXSF4ELF0Z2LGDM"])             # settled: never proposed again

    def test_guard_blocks_if_the_account_no_longer_qualifies_for_the_chow_path(self):
        mock.reset()
        store = Store(Path(tempfile.mkdtemp()) / "g.db")
        store.db.execute("INSERT INTO proposals(key,status) VALUES('z','pending')")
        # Alliance has $0 revenue and AR, so a chow-mode SOP guard must refuse and write nothing
        alliance = "00116ETS45BL7DTQP7"
        bad = {"key": "z", "result": None, "guards": [{"type": "sop", "account_id": alliance, "mode": "chow"}],
               "actions": [{"op": "patch", "account_id": alliance, "fields": {"chow_current_account": "0017JP8Z1UQ763BVK3"}}]}
        self.assertEqual(applier.apply(bad, self.crm, store)[0], "blocked")
        self.assertEqual(self.crm.get_account(alliance)["chow_current_account"], "")


if __name__ == "__main__":
    unittest.main()
