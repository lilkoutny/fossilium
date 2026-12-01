import unittest
from types import SimpleNamespace
from unittest.mock import patch

import hole_news as news


def response(payload):
    return SimpleNamespace(raise_for_status=lambda: None, json=lambda: payload)


class JournalIntakeTests(unittest.TestCase):
    def test_broad_search_filters_irrelevant_hits_and_keeps_real_journal_name(self):
        item = {"DOI": "10.3897/fr.29.208273", "title": ["A new dinosaur fossil from Patagonia"],
                "container-title": ["Fossil Record"],
                "abstract": "We describe a dinosaur fossil and discuss its palaeontology in detail, compare related specimens, assess its age, and explain evolutionary implications.",
                "published-online": {"date-parts": [[2026, 11, 20]]}}
        irrelevant = dict(item, DOI="10.5555/irrelevant", title=["A new marine sponge"], abstract="Marine sponge ecology and reef communities." )
        with patch.object(news.requests, "get", return_value=response({"message": {"items": [item, irrelevant]}})):
            out = news.hole_breite_fachpublikationen(today="2026-11-30")
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["quelle"], "Fossil Record")
        self.assertTrue(out[0]["journal_abstract"])
        self.assertNotIn("journal_metadata", out[0])

    def test_missing_abstract_uses_doi_metadata_or_metadata_only(self):
        item = {"DOI": "10.3897/fr.29.208273", "title": ["A dinosaur bone from a new species"],
                "container-title": ["Fossil Record"], "published": {"date-parts": [[2026, 11, 20]]}}
        detail = dict(item, abstract="<jats:p>We describe the dinosaur bone and its fossil context in detail, compare related specimens, assess its age, and discuss the implications for evolutionary history.</jats:p>")
        with patch.object(news.requests, "get", side_effect=[response({"message": {"items": [item]}}),
                                                               response({"message": detail}),
                                                               *[response({"message": {"items": []}}) for _ in range(5)]]) as get:
            out = news.hole_breite_fachpublikationen(today="2026-11-30")
        self.assertIn("We describe the dinosaur bone", out[0]["text"])
        self.assertTrue(out[0]["journal_abstract"])
        self.assertEqual(get.call_count, 7)

    def test_missing_abstract_never_becomes_title(self):
        item = {"DOI": "10.3897/fr.29.208273", "title": ["A dinosaur bone from a new species"],
                "container-title": ["Fossil Record"], "published": {"date-parts": [[2026, 11, 20]]}}
        with patch.object(news.requests, "get", side_effect=[response({"message": {"items": [item]}}),
                                                               response({"message": item}),
                                                               *[response({"message": {"items": []}}) for _ in range(5)]]):
            out = news.hole_breite_fachpublikationen(today="2026-11-30")
        self.assertNotIn("text", out[0])
        self.assertTrue(out[0]["journal_metadata"])


if __name__ == "__main__":
    unittest.main()
