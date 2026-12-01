"""Administrator (website) and contacts (CRM) are shown to the reviewer as context; they never affect matching."""
import unittest

from operators import bellhaven as op
from ownership_sync.pipeline import generate
from ownership_sync.sources.bellhaven import parse_detail
from tests.helpers import locations, snapshot_accounts, snapshot_contacts

HTML = """<h1>Bellhaven of Marion</h1><dl class="detail">
<dt>Address</dt><dd>199 Barks Rd W<br>Marion, OH 43302</dd>
<dt>Care Offerings</dt><dd><span class="badge">Assisted Living</span></dd>
<dt>Administrator</dt><dd>Doug Amato</dd><dt>Phone</dt><dd>(517) 847-7948</dd></dl>"""


class Contacts(unittest.TestCase):
    def test_scraper_reads_administrator_and_phone(self):
        loc = parse_detail(HTML, "http://x/marion")
        self.assertEqual((loc.administrator, loc.phone), ("Doug Amato", "(517) 847-7948"))

    def test_scraper_tolerates_a_page_without_an_administrator(self):
        loc = parse_detail(HTML.replace("<dt>Administrator</dt><dd>Doug Amato</dd>", ""), "http://x/marion")
        self.assertEqual(loc.administrator, "")

    def test_cards_show_website_administrator_and_crm_contacts_side_by_side(self):
        _, props = generate(op, snapshot_accounts(), locations(), None, snapshot_contacts())
        c = next(p for p in props if p.type == "create" and "Union Square" in p.title)
        self.assertEqual(c.evidence["website"]["administrator"], "Phil Holloway")
        rec = next(a for a in c.evidence["crm"] if a["role"] == "ruled-out")
        self.assertEqual([x["name"] for x in rec["contacts"]], ["Dale Croft"])
        self.assertTrue(rec["phone"])

    def test_every_crm_record_carries_a_contacts_list_even_when_empty(self):
        _, props = generate(op, snapshot_accounts(), locations(), None, snapshot_contacts())
        recs = [a for p in props for a in p.evidence["crm"]]
        self.assertTrue(recs and all(isinstance(a["contacts"], list) for a in recs))

    def test_contacts_never_change_what_is_proposed(self):
        with_c = {p.key for p in generate(op, snapshot_accounts(), locations(), None, snapshot_contacts())[1]}
        without = {p.key for p in generate(op, snapshot_accounts(), locations(), None, None)[1]}
        self.assertEqual(with_c, without)

    def test_chow_card_says_contacts_stay_on_the_old_account(self):
        _, props = generate(op, snapshot_accounts(), locations(), None, snapshot_contacts())
        chow = [p for p in props if p.type == "chow"]
        self.assertTrue(chow and all("contacts" in " ".join(p.evidence["info"]) for p in chow))


if __name__ == "__main__":
    unittest.main()
