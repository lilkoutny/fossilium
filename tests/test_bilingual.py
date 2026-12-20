import copy
import re
import unittest
from unittest.mock import patch

import news_pipeline as news
from publikationen import languages, render, build_site as site


class BilingualSiteTest(unittest.TestCase):
    def test_both_sites_reproducible(self):
        for path, html in site.build().items():
            with self.subTest(path=path):
                self.assertEqual(html, (site.ROOT / path).read_text(encoding="utf8"))
                self.assertNotRegex(html, r"@@\w+@@")

    def test_archive_visibility_and_article_links(self):
        for feed in ('news.json','news-archiv.json'):
            de = site.load(feed)['meldungen']
            en = site.load('en/'+feed)['meldungen']
            for original, translated in zip(de, en, strict=True):
                for field in ('url','datum','relevant','duplikat_von','quelle'):
                    self.assertEqual(translated.get(field),original.get(field))
                self.assertNotEqual(original['zusammenfassung'],translated['zusammenfassung'])
                if original.get('publikation'):
                    self.assertEqual(translated['publikation'],'/en'+original['publikation'])
                    self.assertTrue((site.ROOT/translated['publikation'][1:]/'index.html').is_file())

    def test_alternates_and_citations(self):
        for a in site.load('publikationen/artikel.json')['artikel']:
            path = 'publikationen/'+a['slug']+'/'
            for lang in ('en','de'):
                page = render.render(a, lang)
                self.assertIn('<html lang="'+lang+'">',page)
                for target in ('de','en'):
                    self.assertIn('href="'+languages.route(target,path)+'"',page)
                    self.assertIn('hreflang="'+target+'" href="'+languages.ORIGIN+languages.route(target,path)+'"',page)
            de, en = render.render(a),render.render(a,'en')
            self.assertEqual(re.findall(r'href="#quelle-[^"]+"', de),
                             re.findall(r'href="#quelle-[^"]+"', en))
            self.assertIn("Back to research",en)
            self.assertNotIn("Zurück zur Forschung",en)

    def test_rejects_corrupt_english(self):
        de = site.load('publikationen/artikel.json')['artikel'][0]
        en = copy.deepcopy(de['en'])
        en['abschnitte'][0]['absatz'][0] += '[[S95]]'
        with self.assertRaises(ValueError):
            languages.check_prose(de,en)
        en = copy.deepcopy(de['en'])
        en['abschnitte'].pop()
        with self.assertRaises(ValueError):
            languages.check_prose(de,en)

    def test_rejects_profile_with_genus_only_name(self):
        original_load = site.load

        def load_with_genus_only(path):
            data = original_load(path)
            if path == "locales/dinodex.json":
                data = copy.deepcopy(data)
                entry = next(entry for entry in data if entry["id"] == "tyrannosaurus")
                entry["name"] = entry["name"].split()[0]
            return data

        with patch.object(site, "load", side_effect=load_with_genus_only):
            with self.assertRaises(ValueError):
                site.home("de")

    def test_daily_dino_name_is_present_in_both_site_variants(self):
        entry = next(item for item in site.load("locales/dinodex.json")
                     if item["id"] == "triceratops")
        name = entry["name"]
        for lang in ("de", "en"):
            page = site.home(lang)
            marker = page.index('id="tagesDino"')
            element = page[page.rfind("<a ", 0, marker):page.index("</a>", marker) + 4]
            with self.subTest(lang=lang):
                self.assertRegex(element, rf'class="entdecker-label">{re.escape(name)} ·')
                self.assertRegex(element, rf'alt="[^"]*{re.escape(name)}[^"]*"')
                self.assertRegex(element, rf'aria-label="[^"]*{re.escape(name)}[^"]*"')

    def test_daily_claude_response_builds_a_bilingual_article(self):
        candidate={'url':'https://example.org/fossil','quelle':'Journal','journal_abstract':True,'titel':'Fossil'}
        source={'text':'abstract '*80,'date':'2026-02-01','url':candidate['url'],'titel':'Fossil',
                'id':'S1','umfang':'Crossref-Abstract; Volltext der Studie nicht geprüft'}
        decision={'decisions':[{'url':candidate['url'],'relevant':True,'category':'dinosaur','reason':'Dinosaurier'}]}
        de = "Vor der Untersuchung waren die Fußspuren im Sand kaum zu erkennen.[[S1]] "*6
        en = "Before the investigation the tracks in the sand were barely visible.[[S1]] "*6
        prose = f"# Fußspuren\nEin neuer Fund.\n## Fund\n{de}\n## Deutung\n{de}\n===EN===\n# Footprints\nA new find.\n## Discovery\n{en}\n## Interpretation\n{en}"
        with patch.object(news,"classify_batch",return_value=decision),patch.object(news,"call_claude",return_value=prose) as model:
            response=news.write_article(candidate,source)
            model.assert_called_once()
        a=news.build_article(response,candidate,source,"2026-02-03",require_english=True)
        self.assertIn("study’s published abstract",a["en"]["untertitel"])
        self.assertIn("Footprints",render.render(a,"en"))
        response.pop("en")
        with self.assertRaisesRegex(ValueError,"English article missing"):
            news.build_article(response,candidate,source,"2026-02-03",require_english=True)

if __name__ == '__main__':
    unittest.main()
