import unittest

from catalog import get_endpoint, list_changes, search_docs


class Catalog(unittest.TestCase):
    def test_exact_deprecated_route_cites_replacement(self):
        result = get_endpoint("get", "/v1/orders/{id}")
        self.assertTrue(result["deprecated"])
        self.assertEqual(result["replacement"], "/v2/orders/{id}")
        self.assertEqual(result["source"], "docs.json#D-101")

    def test_search_pagination(self):
        self.assertEqual(search_docs("cursor pagination", "v2", 1)[0]["id"], "D-203")

    def test_unknown_does_not_invent(self):
        self.assertFalse(get_endpoint("GET", "/nonsense")["found"])
        self.assertEqual(search_docs("penguins"), [])

    def test_changelog_contains_only_selected_version(self):
        result = list_changes("v2")
        self.assertEqual(result[0]["source"], "changelog.json#C-201")
        self.assertTrue(all(d["version"] == "v2" for d in result))

    def test_bad_input_rejected(self):
        with self.assertRaises(ValueError):
            search_docs("get", "v3")
        with self.assertRaises(ValueError):
            search_docs("get", limit=-1)
