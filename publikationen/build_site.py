"""Compile the German and English Fossilium sites from shared editorial records.

Run from the repository root: python -m publikationen.build_site [--check].
No network, credentials or client-side translation service.
"""
import argparse
import json
import re
from pathlib import Path

from . import languages, legal, render

ROOT = Path(__file__).resolve().parent.parent

def load(path):
    return json.loads((ROOT / path).read_text("utf-8"))

def dump(obj):
    return json.dumps(obj, ensure_ascii=False, indent=2) + "\n"

def home(lang):
    messages = load("locales/ui.json")
    ui = {key: entry[lang] for key,entry in messages.items()}
    data = []
    terms = {messages[k]["de"]: ui[k] for k in ("triassic","jurassic","cretaceous","meat","plants","both")}
    catalog = load("locales/dinodex.json")
    for d in catalog:
        name = d.get("name")
        if not isinstance(name, str) or not re.fullmatch(r"[A-Z][a-z]+ [a-z]+", name):
            raise ValueError(f'Expected a full scientific name (Genus species) for {d["id"]}: {name!r}')
    # One order for cards, filters, map locations and profile navigation in both languages.
    for d in sorted(catalog, key=lambda entry: entry["name"].casefold()):
        values = d[lang]
        if values.keys() != d["de"].keys() or len(values["text"]) != len(d["de"]["text"]):
            raise ValueError(f'Incomplete profile {d["id"]}')
        item = {key:value for key,value in d.items() if key not in languages.NAMES}
        item.update(values, zeit=terms[d["zeit"]], kost=terms[d["kost"]])
        if lang == "en":
            for image_key in ("bild", "bildGross"):
                if image_key in item:
                    item[image_key] = "/" + item[image_key].lstrip("/")
        data.append(item)
    ui.update(dinos=dump(data).strip().replace("<", r"\u003c"),
              locale=lang, head=languages.head(lang), switch=languages.switch(lang), legalLink=languages.legal_link(lang),
              assetRoot="/" if lang == "en" else "", dinoTotal=str(len(data)),
              dailyName=next(d["name"] for d in data if d["id"] == "triceratops"),
              newsRoot=r"en\/" if lang=="en" else "")
    template = (ROOT / "locales/home.html.in").read_text("utf-8")
    return re.sub(r"@@(\w+)@@", lambda m: ui[m[1]], template)

def english_feed(feed, translations):
    items = []
    for item in feed["meldungen"]:
        key = (item["titel"], item["zusammenfassung"])
        if key not in translations:
            raise ValueError(f'Missing English news translation for {item["url"]}')
        title, lead = translations[key]
        if not title or not lead or key == (title,lead):
            raise ValueError(f'Empty English text for {item["url"]}')
        # Keep the same dates, visibility and duplicate flags. Internal classifier
        # explanations in German have no place in the English front end.
        entry = {k:item[k] for k in ("quelle","url","datum","news_datum","study_datum",
                 "erstmals_angezeigt","relevant","duplikat_von","relevanz_kategorie") if k in item}
        for k in ("news_datum","study_datum"):
            if k in entry:
                entry[k] = languages.reference_text().get(entry[k],entry[k])
        if item.get("publikation"):
            entry["publikation"] = "/en" + item["publikation"]
        entry.update(titel=title, zusammenfassung=lead)
        items.append(entry)
    return {"stand":feed["stand"], "meldungen":items}

def build():
    articles = load("publikationen/artikel.json")
    render.validate(articles)
    result = {Path("index.html"):home("de"), Path("en/index.html"):home("en")}
    operator = legal.load()
    for lang in languages.NAMES:
        path = Path(languages.route(lang, "impressum/").lstrip("/")) / "index.html"
        result[path] = legal.render(lang, operator)
    # Pre-existing briefs with different wording retain their own translations.
    translations = {(x["de"]["titel"],x["de"]["zusammenfassung"]):
                    (x["en"]["titel"],x["en"]["zusammenfassung"]) for x in load("locales/news-legacy.json")}
    manifests = {lang: [] for lang in languages.NAMES}
    for a in articles["artikel"]:
        path = "publikationen/" + a["slug"] + "/"
        en = a["en"]
        translations[a["titel"],a["untertitel"]] = en["titel"],en["untertitel"]
        for lang, copy in [("de",a),("en",en)]:
            url = languages.route(lang,path)
            manifests[lang].append({"original_url":a["original_url"],"pfad":url,"titel":copy["titel"]})
            result[Path(url[1:])/"index.html"] = render.render(a,lang)
    for lang, entries in manifests.items():
        result[Path(languages.route(lang,"publikationen/index.json")[1:])] = dump({"artikel":entries})
    for feed in ("news.json","news-archiv.json"):
        result[Path("en")/feed] = dump(english_feed(load(feed),translations))
    return result

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    outputs = build()
    outdated = []
    for name, content in outputs.items():
        path = ROOT / name
        if path.is_file() and path.read_text("utf-8") == content:
            continue
        if args.check:
            outdated.append(str(name))
        else:
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_text(content,"utf-8")
    if outdated:
        raise SystemExit("Run python -m publikationen.build_site to update " + ", ".join(outdated))
    print(f"DE + EN: {len(outputs)} files checked.")

if __name__ == "__main__":
    main()
