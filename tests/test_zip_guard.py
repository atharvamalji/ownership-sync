"""Fallback match tolerates a zip typo but not a zip from a different region; both stay flagged for review."""
import unittest

from operators import bellhaven as op
from ownership_sync.match import match_locations
from ownership_sync.models import Location


def acct(**kw):
    base = dict(account_id="X1", name="Some Place", parent_id="", parent_name="", billing_street="2222 Gallia St",
                billing_city="Portsmouth", billing_state="OH", billing_zip="45626", care_type="", status="Active",
                phone="", lifetime_revenue=0, outstanding_ar=0, chow_current_account="", duplicate_of_account="",
                note="", created_by_candidate=False, updated_at="")
    base.update(kw)
    return base


LOC = Location(name="Bellhaven of Portsmouth", street="2222 Gallia St", city="Portsmouth", state="OH", zip="45662",
               care=["Assisted Living"], phone="", url="http://x/portsmouth")


class ZipGuard(unittest.TestCase):
    def test_digit_swap_typo_matches_by_street_city_and_is_flagged(self):
        m = match_locations([LOC], [acct()], op)[0]
        self.assertEqual(m.tier, "street_city")
        self.assertTrue(m.review_notes)
        self.assertIn("45626", m.review_notes[0])
        self.assertIn("45662", m.review_notes[0])

    def test_zip_from_a_different_region_is_not_a_street_city_match(self):
        m = match_locations([LOC], [acct(billing_zip="90210")], op)[0]
        self.assertNotEqual(m.tier, "street_city")

    def test_far_zip_with_an_unrelated_name_becomes_a_create_not_a_match(self):
        m = match_locations([LOC], [acct(billing_zip="90210")], op)[0]
        self.assertIsNone(m.survivor)



class SurvivorPrefersAccountWithAParent(unittest.TestCase):
    """Kettering: of two otherwise-equal accounts, keep the one that carries ownership history (a parent)."""

    def test_account_with_parent_beats_parentless_account_even_with_a_higher_id(self):
        loc = Location(name="Bellhaven of Kettering", street="3313 Wilmington Pike", city="Kettering", state="OH",
                       zip="45429", care=[], phone="", url="http://x/kettering")
        orphan = acct(account_id="A_ORPHAN", billing_street="3313 Wilmington Pike", billing_city="Kettering", billing_zip="45429")
        parented = acct(account_id="Z_PARENTED", billing_street="3313 Wilmington Pike", billing_city="Kettering",
                        billing_zip="45429", parent_id="0017HARBORVIEW", parent_name="Harborview Care Group (Parent Account)")
        m = match_locations([loc], [orphan, parented], op)[0]
        self.assertEqual(m.survivor["account_id"], "Z_PARENTED")
        self.assertFalse(m.review_notes)                         # a real reason now exists, so it is no longer a coin flip

    def test_two_parentless_accounts_are_still_a_flagged_tie(self):
        loc = Location(name="Bellhaven of Kettering", street="3313 Wilmington Pike", city="Kettering", state="OH",
                       zip="45429", care=[], phone="", url="http://x/kettering")
        a = acct(account_id="A", billing_street="3313 Wilmington Pike", billing_city="Kettering", billing_zip="45429")
        b = acct(account_id="B", billing_street="3313 Wilmington Pike", billing_city="Kettering", billing_zip="45429")
        self.assertTrue(match_locations([loc], [a, b], op)[0].review_notes)

    def test_billing_history_still_outranks_having_a_parent(self):
        loc = Location(name="Bellhaven of Kettering", street="3313 Wilmington Pike", city="Kettering", state="OH",
                       zip="45429", care=[], phone="", url="http://x/kettering")
        rich = acct(account_id="RICH", billing_street="3313 Wilmington Pike", billing_city="Kettering", billing_zip="45429",
                    lifetime_revenue=90000)
        parented = acct(account_id="P", billing_street="3313 Wilmington Pike", billing_city="Kettering", billing_zip="45429",
                        parent_id="0017X", parent_name="X (Parent Account)")
        self.assertEqual(match_locations([loc], [rich, parented], op)[0].survivor["account_id"], "RICH")


if __name__ == "__main__":
    unittest.main()
