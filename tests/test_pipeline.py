"""Offline expectations: the snapshot CRM + saved website listing must yield these proposals."""
import unittest

from operators import bellhaven as op
from ownership_sync.pipeline import generate
from tests.helpers import locations, snapshot_accounts


class Pipeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.accts = snapshot_accounts()
        cls.byname = {a["name"]: a for a in cls.accts}
        cls.matches, cls.props = generate(op, cls.accts, locations())

    def of(self, type_, name):
        a = self.byname[name]
        return [p for p in self.props if p.type == type_ and p.subject == a["account_id"]]

    def test_every_location_is_classified(self):
        self.assertEqual(len(self.matches), 35)

    def test_sop_billing_history_goes_chow_and_old_account_is_untouched(self):
        for name in ("Bellhaven of Tiffin", "Bellhaven of Marietta"):
            self.assertEqual(len(self.of("chow", name)), 1, name)
            self.assertEqual(self.of("reparent", name), [], "must NOT re-parent an account with revenue AND AR")
            self.assertEqual(self.of("rename", name), [], "old account must be left exactly as is")
            old_id = self.byname[name]["account_id"]
            writes = [a for p in self.props for a in p.actions if a["op"] == "patch" and a["account_id"] == old_id]
            self.assertEqual([list(w["fields"]) for w in writes], [["chow_current_account"]])
            create = self.of("chow", name)[0].actions[0]
            self.assertEqual(create["op"], "create")
            self.assertEqual(create["fields"]["parent_id"], op.PARENT_ID)

    def test_no_revenue_or_no_ar_is_reparented_directly(self):
        self.assertEqual(len(self.of("reparent", "Bellhaven Crossings of Lima")), 1)       # revenue, AR = 0
        self.assertEqual(len(self.of("reparent", "Cedar Trail of Zanesville")), 1)         # no revenue
        self.assertEqual(len(self.of("reparent", "Bellhaven Meadows of Findlay")), 1)      # no parent at all

    def test_name_collision_in_other_state_is_not_a_match(self):
        creates = [p for p in self.props if p.type == "create" and "Amberly" in p.title]
        self.assertEqual(len(creates), 1)
        self.assertTrue(creates[0].evidence["rejected_candidates"])

    def test_other_parents_similar_name_is_not_assumed_to_be_the_facility(self):
        """Union Square: CRM account is in the same city under Juniper Point on a different street -> create, don't re-parent."""
        jp = self.byname["Union Square Senior Living"]
        self.assertEqual([p for p in self.props if p.subject == jp["account_id"]], [], "must not touch the other parent's account")
        c = next(p for p in self.props if p.type == "create" and "Union Square" in p.title)
        self.assertEqual(c.risk, "review")
        self.assertTrue(any(jp["account_id"] in r for r in c.evidence["rejected_candidates"]))

    def test_ruled_out_account_is_shown_to_the_reviewer_as_a_full_record(self):
        c = next(p for p in self.props if p.type == "create" and "Union Square" in p.title)
        rec = [a for a in c.evidence["crm"] if a["role"] == "ruled-out"]
        self.assertEqual(len(rec), 1)
        self.assertEqual((rec[0]["account_id"], rec[0]["billing_street"]), ("001GNU41AVXZRLLJ9P", "240 Market St"))
        self.assertIn("Juniper Point", rec[0]["parent_name"])                 # the reviewer can see WHICH other company
        note = c.evidence["review_notes"][0]
        self.assertIn("Juniper Point", note)
        self.assertIn("240 Market St", note)
        amberly = next(p for p in self.props if p.type == "create" and "Amberly" in p.title)
        self.assertTrue(any(a["role"] == "ruled-out" and a["billing_state"] == "CO" for a in amberly.evidence["crm"]))

    def test_same_parent_name_match_still_works_for_address_typos(self):
        self.assertEqual(len(self.of("fix_address", "Bellhaven of Ashtabula")), 1)     # PO Box vs street, same parent

    def test_every_fallback_match_is_flagged_for_review(self):
        for m in self.matches:
            if m.tier in ("street_city", "name_city"):
                self.assertTrue(m.review_notes, f"{m.location.name} ({m.tier}) must carry a review note")
        for p in self.of("fix_address", "Bellhaven of Portsmouth"):
            self.assertEqual(p.risk, "review")                                          # zip typo: street+city match only

    def test_exact_address_matches_are_not_flagged_for_that_reason(self):
        for p in self.of("rename", "Riverbend Manor Care Center"):
            self.assertEqual(p.risk, "low")

    def test_duplicates_point_at_survivor_and_go_inactive(self):
        d = self.of("duplicate", "Cedar Trail of Monroe")[0]
        self.assertEqual(d.actions[0]["fields"]["status"], "Inactive")
        self.assertEqual(d.actions[0]["fields"]["duplicate_of_account"], self.byname["Bellhaven Gardens of Monroe"]["account_id"])

    def test_gone_from_website_with_no_new_owner_is_marked_inactive(self):
        stale = {p.subject: p for p in self.props if p.type == "stale"}
        self.assertEqual(set(stale), {self.byname["Bellhaven Care Center of Alliance"]["account_id"],
                                      self.byname["Bellhaven of Coldwater"]["account_id"]})
        for p in stale.values():
            self.assertEqual(p.actions[0]["fields"]["status"], "Inactive")

    def test_sandusky_moved_to_millstone_is_a_chow_link_and_nothing_else(self):
        """Gone from the website + billing history + another parent holds the SAME address => billing SOP: link only."""
        old, new = self.byname["Bellhaven of Sandusky"], self.byname["Millstone Care of Sandusky"]
        mine = [p for p in self.props if p.subject == old["account_id"]]
        self.assertEqual([p.type for p in mine], ["chow_link"])                       # not a stale card any more
        p = mine[0]
        self.assertEqual(p.actions, [{"op": "patch", "account_id": old["account_id"],
                                      "fields": {"chow_current_account": new["account_id"]}}])   # ONLY the link: no status, note, parent
        self.assertEqual(p.risk, "review")                                           # an inference: always for a person
        self.assertEqual({a["role"] for a in p.evidence["crm"]}, {"stale-account", "new-owner-account"})
        self.assertEqual([x for x in self.props if x.subject == new["account_id"]], [])   # the new owner's account is never touched

    def test_every_new_owner_card_is_flagged_and_never_changes_the_parent(self):
        for p in (x for x in self.props if x.type in ("chow_link", "retire")):
            self.assertEqual(p.risk, "review")
            self.assertTrue(all("parent_id" not in a["fields"] for a in p.actions))

    def test_scratch_accounts_and_parents_are_never_touched(self):
        for p in self.props:
            for a in p.actions:
                self.assertNotIn(a.get("account_id"), op.IGNORE_ACCOUNT_IDS)
                self.assertNotIn("(Parent Account)", self.byname.get(next((n for n, x in self.byname.items() if x["account_id"] == a.get("account_id")), ""), {}).get("name", ""))

    def test_clean_accounts_get_no_proposals(self):
        for name in ("Bellhaven of Marion", "Bellhaven of Goshen", "Bellhaven Woods of Toledo"):
            self.assertFalse([p for p in self.props if p.subject == self.byname[name]["account_id"]], name)

    def test_keys_are_stable_and_unique(self):
        _, again = generate(op, self.accts, locations())
        self.assertEqual([p.key for p in self.props], [p.key for p in again])
        self.assertEqual(len({p.key for p in self.props}), len(self.props))


if __name__ == "__main__":
    unittest.main()
