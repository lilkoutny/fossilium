import unittest
from types import SimpleNamespace
from unittest.mock import patch

import hole_news as news


def response(payload):
    return SimpleNamespace(raise_for_status=lambda: None, json=lambda: payload)


class JournalIntakeTests(unittest.TestCase):
    def test_partial_date_stays_pending_without_inventing_a_day(self):
        item = {"DOI": "10.1000/tracks", "title": ["Theropod and pterosaur footprints"], "container-title": ["Journal"],
                "published-online": {"date-parts": [[2026, 11]]}, "abstract": "Fossil evidence " * 25}
        with patch.object(news.requests, "get", return_value=response({"message": {"items": [item]}})):
            result, = news.hole_breite_fachpublikationen(today="2026-12-01")
        self.assertEqual(result["study_period"], "2026-11")
        self.assertTrue(result["journal_metadata"])
        self.assertNotIn("study_datum", result)

    def test_registry_throttling_waits_before_repeating_the_request(self):
        busy = SimpleNamespace(status_code=429, headers={"Retry-After": "3"})
        success = response({"message": {"items": []}})
        with patch.object(news.requests, "get", side_effect=[busy, success]) as get, patch.object(news.time, "sleep") as pause:
            self.assertIs(news._crossref_get("https://api.crossref.org/works"), success)
        self.assertEqual(get.call_count, 2)
        pause.assert_called_once_with(3)

    def test_direct_journal_does_not_require_a_known_dinosaur_name_in_its_title(self):
        item = {"DOI": "10.1000/unknown", "title": ["A new taxon from the west"], "abstract": "An anatomy description " * 15,
                "published": {"date-parts": [[2026, 11, 25]]}}
        with patch.object(news.requests, "get", return_value=response({"message": {"items": [item]}})) as get:
            result, = news.hole_journal_kandidaten(today="2026-12-01", issn="1937-2809")
        self.assertEqual(get.call_args.args[0], "https://api.crossref.org/journals/1937-2809/works")
        self.assertEqual(result["quelle"], "Journal of Vertebrate Paleontology")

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
