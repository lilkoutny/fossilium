import re
import unittest

from publikationen import build_site, languages, legal


class LegalNoticeTest(unittest.TestCase):
    def test_notice_reachable_from_each_content_page(self):
        pages = build_site.build()
        for path, content in pages.items():
            if path.suffix != ".html":
                continue
            with self.subTest(path=path):
                lang = "en" if path.parts[0] == "en" else "de"
                url = languages.route(lang, "impressum/")
                if path.parent.name == "impressum":
                    self.assertIn(f'href="{languages.ORIGIN}{url}"', content)
                    self.assertNotIn("noindex", content)
                else:
                    self.assertIn(f'class="legal-link" href="{url}"', content)

    def test_contacts_and_editorial_address_in_both_languages(self):
        operator = {"name": "Testredaktion", "address": ["Musterweg 1", "12345 Musterstadt", "Deutschland"],
                    "email": "redaktion@example.org", "phone": "+49 30 12345678", "same_as_operator": True}
        for lang in languages.NAMES:
            with self.subTest(lang=lang):
                page = legal.render(lang, operator)
                self.assertIn('href="mailto:' + operator["email"] + '"', page)
                self.assertIn('href="tel:' + re.sub(r"[^0-9+]", "", operator["phone"]) + '"', page)
                self.assertGreaterEqual(page.count(operator["name"]), 2)
                self.assertGreaterEqual(page.count(operator["address"][0]), 2)
                self.assertIn("Deutschland" if lang == "de" else "Germany", page)
                self.assertIn('href="' + languages.route(lang) + '">', page)

    def test_incomplete_legal_details_block_publication(self):
        data = {"name": "Testredaktion", "address": ["Musterweg 1", "12345 Musterstadt"],
                "email": "redaktion@example.org", "phone": "+49 30 12345678", "same_as_operator": True}
        for change in ({"name": ""}, {"address": []}, {"phone": "abc"}, {"email": "ungültig"},
                       {"same_as_operator": False, "editorial_responsible": {"name": "Testredaktion"}}):
            with self.subTest(field=next(iter(change))):
                with self.assertRaises(ValueError):
                    legal.render("de", {**data, **change})


    def test_separate_editor_and_contact_form(self):
        operator = {"name": "Testredaktion", "address": ["Musterweg 1", "12345 Musterstadt"],
                    "email": "redaktion@example.org", "public_contact": "https://example.org/contact",
                    "editorial_responsible": {"name": "Editor Test", "address": ["Musterweg 2", "12345 Musterstadt", "Deutschland"]}}
        page = legal.render("en", operator)
        self.assertIn("Editor Test<br>Musterweg 2<br>12345 Musterstadt<br>Germany", page)
        self.assertIn('href="https://example.org/contact"', page)
        self.assertNotIn('href="tel:', page)
