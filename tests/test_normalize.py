import unittest

from ownership_sync.normalize import addr_key, name_core, name_similarity, street_key


class Normalize(unittest.TestCase):
    def test_street_variants_are_equal(self):
        self.assertEqual(street_key("4850 NW Sylvania Ave"), street_key("4850 Northwest Sylvania Avenue"))
        self.assertEqual(street_key("199 Barks Rd W"), street_key("199 Barks Road West"))
        self.assertEqual(street_key("980 W Michigan Ave"), street_key("980 West Michigan Avenue"))

    def test_different_streets_differ(self):
        self.assertNotEqual(street_key("2222 Gallia St"), street_key("2222 Gallia Ave"))

    def test_zip_is_part_of_address_key(self):
        self.assertNotEqual(addr_key("2222 Gallia St", "45662"), addr_key("2222 Gallia St", "45626"))

    def test_name_core_strips_generic_words(self):
        self.assertEqual(name_core("Bellhaven at Union Square"), name_core("Union Square Senior Living"))
        self.assertGreaterEqual(name_similarity("Bellhaven of Ashtabula", "Bellhaven of Ashtabula"), 0.99)

    def test_unrelated_names_score_low(self):
        self.assertLess(name_similarity("Bellhaven of Marion", "Bellhaven of Kalamazoo"), 0.5)


if __name__ == "__main__":
    unittest.main()
