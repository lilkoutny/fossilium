"""Render the bilingual Fossilium legal notice and its editorial disclosure."""
from __future__ import annotations

import html
import json
import re
from pathlib import Path
from urllib.parse import urlparse

from . import languages

DATA = Path(__file__).resolve().parents[1] / "locales" / "operator.json"
CORE = ("name", "address", "email", "editorial_responsible")

TEXT = {
    "de": {"title": "Impressum", "draft": "Entwurf – Angaben noch nicht vollständig",
           "operator": "Betreiber", "representation": "Vertretung",
           "address": "Anschrift", "email": "E-Mail", "phone": "Telefon",
           "contact": "Kontakt", "editorial": "Redaktionelle Verantwortung", "editorial_name": "Name und Anschrift",
           "methods_title": "KI und Quellen",
           "methods": (
               "Unsere Dinosaurier-Rekonstruktionen entstehen eigens für Fossilium. In "
               "unseren Forschungsartikeln fassen wir veröffentlichte Studien und "
               "Wissenschaftsmeldungen in eigenen Worten zusammen und verlinken die Quellen. "
               "Sowohl für die Rekonstruktionen als auch für die Texte setzen wir künstliche "
               "Intelligenz ein. Wenn wir eine Abbildung aus einer Studie zeigen, nennen wir "
               "Urheber, Quelle und Lizenz direkt am Bild."
           ),
           "register": "Register", "vat": "Umsatzsteuer-Identifikationsnummer", "legal": "Rechtsgrundlagen"},
    "en": {"title": "Legal notice", "draft": "Draft – details are not complete yet",
           "operator": "Operator", "representation": "Representation",
           "address": "Address", "email": "Email", "phone": "Telephone",
           "contact": "Contact", "editorial": "Editorial responsibility", "editorial_name": "Name and address",
           "methods_title": "AI and sources",
           "methods": (
               "We create our dinosaur reconstructions specifically for Fossilium. In our "
               "research articles, we summarise published studies and science news in our "
               "own words and link to our sources. We use artificial intelligence for both "
               "the reconstructions and the text. When we show a figure from a study, we "
               "credit its creators and name the source and licence in the caption."
           ),
           "register": "Register", "vat": "VAT ID", "legal": "Legal references"},
}


def _text(value):
    if isinstance(value, list):
        return "<br>".join(html.escape(str(x), quote=True) for x in value if str(x).strip())
    return html.escape(str(value), quote=True) if value else ""


def _has_address(person):
    if not isinstance(person, dict) or not isinstance(person.get("name"), str) or not person["name"].strip():
        return False
    lines = person.get("address")
    return isinstance(lines, list) and len(lines) >= 2 and all(isinstance(line, str) and line.strip() for line in lines)


def _address(person, lang):
    lines = list(person.get("address") or [])
    if lang == "en" and lines and lines[-1].strip().casefold() == "deutschland":
        lines[-1] = "Germany"
    return lines


def _phone_number(value):
    return re.sub(r"[\s()./\-]+", "", value or "")


def _valid_operator(operator):
    if not _has_address(operator):
        return False
    if not isinstance(operator.get("email"), str) or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", operator["email"]):
        return False
    phone = operator.get("phone")
    contact = operator.get("public_contact")
    if not (phone or contact):
        return False
    if phone and (not isinstance(phone, str) or not re.fullmatch(r"\+[1-9][0-9]{7,14}", _phone_number(phone))):
        return False
    if contact:
        url = urlparse(contact)
        if url.scheme not in ("http", "https") or not url.hostname:
            return False
    return operator.get("same_as_operator") is True or _has_address(operator.get("editorial_responsible"))


def render(lang, operator, *, draft=False):
    """Return complete static HTML, or refuse publication when core data is absent."""
    if lang not in languages.NAMES:
        raise ValueError("Unknown language")
    if not isinstance(operator, dict):
        raise ValueError("operator must be an object")
    complete = _valid_operator(operator)
    if not draft and not complete:
        raise ValueError("Complete operator data required for publication")
    t = TEXT[lang]
    name = operator.get("name") or ("[Name/Unternehmen ergänzen]" if lang == "de" else "[Add name/company]")
    address = _address(operator, lang)
    editor = operator if operator.get("same_as_operator") is True else operator.get("editorial_responsible")
    editorial = [editor["name"], *_address(editor, lang)] if _has_address(editor) else None

    def field(key, label, value):
        if not value:
            if draft and key in CORE:
                value = "[Angabe ergänzen]" if lang == "de" else "[Add details]"
            else:
                return ""
        if key == "email":
            body = f'<a href="mailto:{html.escape(str(value), quote=True)}">{_text(value)}</a>'
        elif key == "phone":
            body = f'<a href="tel:{_phone_number(value)}">{_text(value)}</a>'
        elif key == "public_contact" and isinstance(value, str) and value.startswith(("https://", "http://")):
            u = html.escape(value, quote=True)
            body = f'<a href="{u}">{u}</a>'
        else:
            body = _text(value)
        return f'<div class="legal-field legal-field-{key}"><dt>{label}</dt><dd>{body}</dd></div>'

    operator_fields = [("name", "Name", name), ("address", t["address"], address),
                       ("representation", t["representation"], operator.get("representation"))]
    contact_fields = [("email", t["email"], operator.get("email")), ("phone", t["phone"], operator.get("phone")),
                      ("public_contact", t["contact"], operator.get("public_contact")), ("register", t["register"], operator.get("register")),
                      ("vat_id", t["vat"], operator.get("vat_id"))]
    editorial_fields = [("editorial_responsible", t["editorial_name"], editorial)]
    def section(heading, fields):
        return f'<section><h2>{heading}</h2><dl>{"".join(field(*x) for x in fields)}</dl></section>'
    sections = [section(t["operator"], operator_fields), section(t["contact"], contact_fields), section(t["editorial"], editorial_fields)]
    draft_meta = '<meta name="robots" content="noindex, nofollow">' if draft else ''
    draft_note = f'<p class="legal-draft" role="note">{t["draft"]}</p>' if draft else ''
    ddg_label = "§ 5 DDG" if lang == "de" else "Section 5 DDG"
    mstv_label = "§ 18 Abs. 2 MStV" if lang == "de" else "Section 18(2) MStV"
    head = languages.head(lang, "impressum/")
    switch = languages.switch(lang, "impressum/")
    return (f'<!doctype html><html lang="{lang}"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1">{draft_meta}{head}'
            f'<link rel="stylesheet" href="/publikationen/artikel.css"><link rel="stylesheet" href="/assets/legal.css">'
            f'<title>{t["title"]} · Fossilium</title></head><body class="legal-page">'
            f'<header class="site-header"><a href="{languages.route(lang)}">Fossil<span>ium</span></a>{switch}</header>'
            f'<main class="legal-content"><h1>{t["title"]}</h1>{draft_note}'
            f'{"".join(sections)}<p class="legal-reference">{t["legal"]}: '
            f'<a href="https://www.gesetze-im-internet.de/ddg/__5.html">{ddg_label}</a> · '
            f'<a href="https://www.gesetze-bayern.de/Content/Document/MStV-18">{mstv_label}</a></p>'
            '<aside class="legal-methods" aria-labelledby="ki-ai">'
            f'<h2 id="ki-ai">{_text(t["methods_title"])}</h2><p>{_text(t["methods"])}</p></aside>'
            '</main></body></html>')


def load():
    return json.loads(DATA.read_text(encoding="utf-8"))
