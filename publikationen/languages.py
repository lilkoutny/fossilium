"""Shared language navigation and article data projection."""
from pathlib import Path
import html
import json
import re
from functools import lru_cache

ORIGIN = "https://fossilium.org"
NAMES = {"de": "Deutsch", "en": "English"}
FLAG = {
    "de": '<path fill="#141414" d="M0 0h50v10H0z"/><path fill="#d21f25" d="M0 10h50v10H0z"/><path fill="#ffcc00" d="M0 20h50v10H0z"/>',
    "en": (
        '<path fill="#012169" d="M0 0h50v30H0z"/>'
        '<path d="M0 0l50 30M50 0L0 30" stroke="#fff" stroke-width="6"/>'
        '<path fill="#c8102e" d="M0 0v2.33L21.11 15H25z M50 0h-3.89L25 12.67V15z '
        'M50 30v-2.33L28.89 15H25z M0 30h3.89L25 17.33V15z"/>'
        '<path d="M25 0v30M0 15h50" stroke="#fff" stroke-width="10"/>'
        '<path d="M25 0v30M0 15h50" stroke="#c8102e" stroke-width="6"/>'
    ),
}

def route(lang, path=""):
    return ("/en/" if lang == "en" else "/") + path

def legal_link(lang):
    label = "Legal notice" if lang == "en" else "Impressum"
    return f'<a class="legal-link" href="{route(lang, "impressum/")}">{label}</a>'

def head(lang, path=""):
    url = lambda code: html.escape(ORIGIN + route(code, path), quote=True)
    links = [f'<link rel="canonical" href="{url(lang)}">']
    for code in NAMES:
        links.append(f'<link rel="alternate" hreflang="{code}" href="{url(code)}">')
    links.append(f'<link rel="alternate" hreflang="x-default" href="{url("de")}">')
    return "\n".join(links) + '\n<link rel="stylesheet" href="/assets/languages.css">\n<script src="/assets/languages.js" defer></script>'

def switch(lang, path=""):
    flag = lambda code: f'<svg class="flag" viewBox="0 0 50 30" aria-hidden="true" focusable="false">{FLAG[code]}</svg>'
    action = "Sprache wählen" if lang == "de" else "Choose language"
    links = []
    for code, name in NAMES.items():
        current = ' aria-current="page"' if code == lang else ""
        url = html.escape(route(code, path), quote=True)
        links.append(f'<a lang="{code}" hreflang="{code}" href="{url}"{current}>{flag(code)} {name}</a>')
    return (f'<details class="languages"><summary aria-label="{action} · {NAMES[lang]}">'
            f'{flag(lang)}{lang.upper()}</summary><div class="lang-options">{"".join(links)}</div></details>')

@lru_cache(maxsize=1)
def reference_text():
    file = Path(__file__).resolve().parents[1] / "locales" / "references.en.json"
    return json.loads(file.read_text(encoding="utf-8"))

def check_prose(a, en):
    """Fail closed on missing text, missing paragraphs or altered references."""
    pairs = [(a["titel"], en["titel"]), (a["untertitel"], en["untertitel"])]
    for de, tr in zip(a["abschnitte"], en["abschnitte"], strict=True):
        pairs.append((de["titel"], tr["titel"]))
        pairs.extend(zip(de["absatz"], tr["absatz"], strict=True))
    for de, tr in pairs:
        if not isinstance(tr, str) or not tr.strip() or (len(de) > 80 and de == tr):
            raise ValueError("Empty or untranslated English text")
        if re.findall(r"\[\[.*?\]\]", de) != re.findall(r"\[\[.*?\]\]", tr):
            raise ValueError("English references differ")
    if a["untertitel"] == en["untertitel"]:
        raise ValueError("Missing English summary")

def english(a):
    en = a["en"]
    check_prose(a, en)
    labels = reference_text()
    result = dict(a)
    result.update(titel=en["titel"], untertitel=en["untertitel"],
                  abschnitte=[dict(de, titel=tr["titel"], absatz=tr["absatz"])
                              for de, tr in zip(a["abschnitte"], en["abschnitte"], strict=True)])
    # Only prose is translated. All URLs, IDs, file paths, licences and dates
    # belong to the original source record, never to a model response.
    result["quellen"] = []
    for q in a["quellen"]:
        title = labels.get(q["titel"], q["titel"])
        title = re.sub(r"\s+", " ", re.sub(r"</?i>", "", title))
        result["quellen"].append(dict(q, titel=title, umfang=labels[q["umfang"]]))
    result["bilder"] = [dict(b, **{k: labels[b[k]] for k in ("alt","beschreibung","credit")})
                        for b in a.get("bilder", [])]
    result["kennzahlen"] = [dict(x, wert=labels.get(x["wert"], x["wert"]), label=labels[x["label"]])
                             for x in a.get("kennzahlen", [])]
    for key in ("datum","study_datum","news_datum"):
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", result[key]):
            result[key] = labels[result[key]]
    return result
