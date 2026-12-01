"""
Fossilium – Paläo-News-Skript
=============================
Prüft alle RSS-Kandidaten auf den Fossilium-Themenbereich und erstellt
für jede neue relevante Meldung einen eigenen Artikel samt Quellenbelegen.
Feed, Archiv, Publikationsseiten und Retry-Status werden gemeinsam vorbereitet.

Benötigt:  pip install requests feedparser
Umgebung:  ANTHROPIC_API_KEY muss gesetzt sein (bei GitHub als Secret).
"""

import calendar
import json
import os
import re
import sys
import time
from pathlib import Path
from datetime import date, datetime, timedelta, timezone
from html import unescape
from urllib.parse import parse_qsl, unquote, urlencode, urlsplit, urlunsplit

import feedparser
import requests
import news_pipeline

# ------------------------------------------------------------------
# Einstellungen – hier kannst du Quellen ergänzen oder tauschen
# ------------------------------------------------------------------
FEEDS = [
    ("ScienceDaily", "https://www.sciencedaily.com/rss/fossils_ruins/dinosaurs.xml"),
    ("ScienceDaily", "https://www.sciencedaily.com/rss/fossils_ruins/paleontology.xml"),
    ("Phys.org", "https://phys.org/rss-feed/archaeology-news/paleontology/"),
    ("scinexx", "http://feeds.feedburner.com/scinexx"),
    ("Spektrum der Wissenschaft", "https://www.spektrum.de/alias/rss/spektrum-de-rss-feed/996406"),
]
MAX_ALTER_TAGE = 3      # Überlappung bei regulären täglichen Abrufen
AUSGABE = "news.json"
ARCHIV = "news-archiv.json"
JOURNALS = {
    "1096-3642": "Zoological Journal of the Linnean Society",
    "2193-0074": "Fossil Record",
    "1937-2809": "Journal of Vertebrate Paleontology",
    "1937-2337": "Journal of Paleontology",
}
SOURCE_HEADERS = {"User-Agent": "FossiliumNews/1.0 (+https://fossilium.org)"}


def normalisiere_url(url):
    """Stabile URL für Archiv-Deduplizierung (Tracking-Parameter entfernt)."""
    if not isinstance(url, str):
        return ""
    try:
        p = urlsplit(url.strip())
        if p.scheme.lower() not in ("http", "https") or not p.netloc or p.username or p.password:
            return ""
        tracking = ("utm_", "fbclid", "gclid", "mc_cid", "mc_eid")
        query = [(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True)
                 if not k.lower().startswith(tracking)]
        return urlunsplit((p.scheme.lower(), p.netloc.lower(), p.path.rstrip("/") or "/",
                           urlencode(query), ""))
    except ValueError:
        return ""

def normalisiere_doi(value):
    """Return a conservative DOI key, or an empty string for non-DOIs."""
    if not isinstance(value, str):
        return ""
    value = unescape(value).strip()
    if re.match(r"^https?://(?:dx\.)?doi\.org/", value, re.I):
        try:
            value = unquote(urlsplit(value).path.lstrip("/"))
        except ValueError:
            return ""
    value = re.sub(r"^doi:\s*", "", value, flags=re.I).strip().rstrip(".,;")
    return value.lower() if re.fullmatch(r"10\.\d{4,9}/[-._;()/:a-z0-9]+", value, re.I) else ""

def _plain_abstract(value):
    if not isinstance(value, str):
        return ""
    value = re.sub(r"<[^>]+>", " ", unescape(value))
    return re.sub(r"\s+", " ", value).strip()


_JOURNAL_TERMS = re.compile(
    r"\b(?:dinosaur(?:s|ian)?|theropod(?:s)?|sauropod(?:s)?|ornithischian(?:s)?|"
    r"hadrosaur(?:s|id|oid)?|ceratops(?:ian)?|tyrannosaur(?:id)?|pterosaur(?:s)?|"
    r"avian dinosaur(?:s)?|early bird(?:s)?|marine reptile(?:s)?|"
    r"ichthyosaur(?:s)?|mosasaur(?:s)?|plesiosaur(?:s)?|palaeontolog(?:y|ical)|"
    r"paleontolog(?:y|ical)|jurassic|lower cretaceous)\b",
    re.I,
)


def _journal_name(item):
    names = item.get("container-title") if isinstance(item, dict) else None
    return next((x.strip() for x in names or [] if isinstance(x, str) and x.strip()), "")


def _crossref_date(item):
    for key in ("published-online", "published", "issued"):
        field = item.get(key) if isinstance(item, dict) else None
        try:
            return date(*field["date-parts"][0])
        except (KeyError, IndexError, TypeError, ValueError):
            continue
    return None


def _crossref_get(url, params=None):
    """Retry a throttled public-registry request without overrunning Retry-After."""
    for attempt in range(3):
        response = requests.get(url, params=params, headers=SOURCE_HEADERS, timeout=(10, 30))
        if getattr(response, "status_code", None) not in (429, 502, 503, 504) or attempt == 2:
            break
        wait = response.headers.get("Retry-After", "")
        if wait and (not wait.isdecimal() or int(wait) > 20):
            break
        time.sleep(max(1, int(wait)) if wait else 2 ** (attempt + 1))
    response.raise_for_status()
    return response


def _publication_month(item):
    for key in ("published-online", "published", "issued"):
        try:
            year, month = item[key]["date-parts"][0]
            return date(year, month, 1)
        except (KeyError, TypeError, IndexError, ValueError):
            continue
    return None


def _doi_metadata(doi):
    """Best-effort official DOI metadata lookup; never invents an abstract."""
    try:
        response = _crossref_get("https://api.crossref.org/works/" + doi)
        message = response.json().get("message", {})
        return message if isinstance(message, dict) and normalisiere_doi(message.get("DOI")) == doi else {}
    except (requests.RequestException, ValueError, TypeError, KeyError):
        return {}


def refresh_journal_candidate(candidate):
    """Rehydrate an older DOI candidate from official Crossref metadata."""
    if not isinstance(candidate, dict):
        return {}
    doi = normalisiere_doi(candidate.get("doi") or candidate.get("url", ""))
    if not doi:
        return {}
    item = _doi_metadata(doi)
    title = next((x.strip() for x in item.get("title", []) if isinstance(x, str) and x.strip()),
                 str(candidate.get("titel", "")).strip())
    study = _crossref_date(item)
    abstract = _plain_abstract(item.get("abstract", ""))
    result = {"doi": doi, "url": "https://doi.org/" + doi, "titel": title,
              "quelle": _journal_name(item) or candidate.get("quelle", "Fachjournal (Crossref)")}
    if study:
        result["study_datum"] = study.isoformat()
        result["news_datum"] = study.isoformat()
    if study and len(abstract.split()) >= 20:
        result.update(text=abstract, journal_abstract=True)
    else:
        result["journal_metadata"] = True
    return result

def hole_journal_kandidaten(today=None, *, issn="1096-3642"):
    """Read the actual journal contents, including titles with unfamiliar taxon names."""
    now = date.fromisoformat(today) if today else datetime.now(timezone.utc).date()
    start = now - timedelta(days=29)
    params = {"filter": f"from-pub-date:{start},until-pub-date:{now.isoformat()},type:journal-article",
              "rows": 100}
    candidates, cursor = {}, "*"
    try:
        for _ in range(3):
            params["cursor"] = cursor
            response = _crossref_get(f"https://api.crossref.org/journals/{issn}/works", params)
            message = response.json()["message"]
            items = message["items"]
            if not isinstance(items, list):
                raise ValueError("Ungültige Crossref-Trefferliste")
            for item in items:
                if not isinstance(item, dict):
                    continue
                doi = normalisiere_doi(item.get("DOI", ""))
                abstract = _plain_abstract(item.get("abstract", ""))
                titles = item.get("title")
                if not isinstance(titles, list):
                    continue
                title = next((_plain_abstract(x) for x in titles if isinstance(x, str) and x.strip()), "")
                online_date = _crossref_date(item)
                if doi and title and len(abstract.split()) >= 20 and online_date and start <= online_date <= now:
                    study_date = online_date.isoformat()
                    candidates.setdefault(doi, {"quelle": _journal_name(item) or JOURNALS[issn],
                        "titel": title, "url": "https://doi.org/" + doi, "text": abstract,
                        "news_datum": study_date, "study_datum": study_date, "doi": doi,
                        "journal_abstract": True})
            cursor = message.get("next-cursor", "")
            if not cursor or len(items) < params["rows"]:
                break
    except (requests.RequestException, ValueError, TypeError, KeyError) as exc:
        print(f"::warning::Crossref-Journal {issn} konnte nicht gelesen werden: {exc}")
    return list(candidates.values())

def hole_breite_fachpublikationen(today=None):
    """Fetch recent Crossref records for dinosaur/paleontology terms across journals."""
    now = date.fromisoformat(today) if today else datetime.now(timezone.utc).date()
    start = now - timedelta(days=29)
    candidates, metadata_cache = {}, {}
    for query in ("dinosaur", "theropod", "pterosaur", "hadrosaur", "sauropodomorph", "mosasaur"):
        try:
            response = _crossref_get("https://api.crossref.org/works", params={"query.title": query,
                "filter": f"from-pub-date:{start.replace(day=1)},until-pub-date:{now.isoformat()},type:journal-article",
                "rows": 100, "select": "DOI,title,abstract,published,published-online,container-title"})
            for item in response.json().get("message", {}).get("items", []):
                if not isinstance(item, dict): continue
                doi = normalisiere_doi(item.get("DOI", ""))
                title = next((_plain_abstract(x) for x in item.get("title", []) if isinstance(x, str) and x.strip()), "")
                abstract = _plain_abstract(item.get("abstract", ""))
                date_value = _crossref_date(item)
                searchable = " ".join((title, abstract))
                if not (doi and title and _JOURNAL_TERMS.search(searchable)):
                    continue
                month = _publication_month(item) if date_value is None else None
                if date_value:
                    if not start <= date_value <= now:
                        continue
                elif month is None or month < start.replace(day=1) or month > now:
                    continue
                detail = item
                # Only a clearly dinosaur/paleontology-specific title gets a DOI fallback.
                if len(abstract.split()) < 20 and _JOURNAL_TERMS.search(title):
                    if doi not in metadata_cache:
                        metadata_cache[doi] = _doi_metadata(doi)
                    detail = metadata_cache[doi] or item
                    abstract = _plain_abstract(detail.get("abstract", ""))
                journal = _journal_name(detail) or _journal_name(item) or "Fachjournal (Crossref)"
                candidate = {"quelle": journal, "titel": title,
                    "url": "https://doi.org/" + doi,
                    "doi": doi}
                date_value = date_value or _crossref_date(detail)
                if date_value:
                    if not start <= date_value <= now:
                        continue
                    candidate.update(news_datum=date_value.isoformat(), study_datum=date_value.isoformat())
                elif month:
                    candidate["study_period"] = month.strftime("%Y-%m")
                if date_value and len(abstract.split()) >= 20:
                    candidate.update(text=abstract, journal_abstract=True)
                else:
                    candidate["journal_metadata"] = True
                candidates.setdefault(doi, candidate)
        except (requests.RequestException, ValueError, TypeError, KeyError) as exc:
            print(f"::warning::Crossref-Fachpublikationen ({query}) nicht gelesen: {exc}")
    return list(candidates.values())


def _valid_news(items):
    fields = ("titel", "zusammenfassung", "quelle", "url", "datum")
    return [dict(item) for item in (items or []) if isinstance(item, dict)
            and all(isinstance(item.get(f), str) and item[f].strip() for f in fields)
            and re.fullmatch(r"\d{4}-\d{2}-\d{2}", item["datum"])
            and _valid_date(item["datum"])
            and normalisiere_url(item["url"])]


def _valid_date(value):
    try:
        datetime.strptime(value, "%Y-%m-%d")
        return True
    except ValueError:
        return False


def merge_archiv(existing, additions, stand):
    """Add-only merge; first seen metadata/date wins for duplicate URLs."""
    old = existing.get("meldungen", []) if isinstance(existing, dict) else []
    merged, seen = [], set()
    for item in list(old) + list(additions or []):
        valid = _valid_news([item])
        if not valid:
            continue
        item = valid[0]
        key = normalisiere_url(item["url"])
        if key in seen:
            continue
        seen.add(key)
        item["url"] = key
        item.setdefault("erstmals_angezeigt", item.get("datum") or stand)
        merged.append(item)
    merged.sort(key=lambda x: x.get("datum", ""), reverse=True)
    return {"stand": stand, "meldungen": merged}


def sichere_archiv(zusaetzlich=()):
    """Sichert den bisherigen gültigen Feed und neue gültige Meldungen."""
    try:
        with open(ARCHIV, encoding="utf-8") as f:
            archiv = json.load(f)
    except FileNotFoundError:
        archiv = {"meldungen": []}
    except (OSError, json.JSONDecodeError) as exc:
        raise SystemExit(f"Fehler: Archiv ist nicht lesbar: {exc}")
    if (not isinstance(archiv, dict) or not isinstance(archiv.get("meldungen"), list)
            or len(_valid_news(archiv["meldungen"])) != len(archiv["meldungen"])):
        raise SystemExit("Fehler: Das Archiv enthält ungültige Daten und bleibt unverändert.")
    try:
        with open(AUSGABE, encoding="utf-8") as f:
            aktuell = json.load(f)
    except (FileNotFoundError, OSError, json.JSONDecodeError):
        aktuell = {}
    daten = merge_archiv(archiv, list(aktuell.get("meldungen", [])) + list(zusaetzlich),
                         datetime.now(timezone.utc).strftime("%Y-%m-%d"))
    tmp = f"{ARCHIV}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(daten, f, ensure_ascii=False, indent=2)
    os.replace(tmp, ARCHIV)
    return daten


def rss_lookback(today, state_file=Path("news-pipeline-state.json")):
    """Catch up after an outage; previously reviewed URLs are still deduplicated."""
    try:
        state = json.loads(state_file.read_text(encoding="utf-8"))
        last = date.fromisoformat(state["last_successful_review"])
    except (OSError, ValueError, TypeError, KeyError):
        return 21
    return min(30, max(MAX_ALTER_TAGE, (today - last).days + 2))


def hole_kandidaten():
    """Every fresh feed entry is reviewed semantically, regardless of source."""
    now = time.time()
    lookback = rss_lookback(datetime.fromtimestamp(now, timezone.utc).date())
    candidates = {}
    for source, url in FEEDS:
        try:
            response = requests.get(url, headers=SOURCE_HEADERS, timeout=(10, 30))
            response.raise_for_status()
            if len(response.content) > 4_000_000:
                raise ValueError("Feed zu groß")
            feed = feedparser.parse(response.content)
            if feed.bozo and not feed.entries:
                raise ValueError("Feed nicht lesbar")
        except Exception as exc:
            print(f"::warning::Feed {source}: {type(exc).__name__}")
            continue
        source_days = max(lookback, 21) if source == "Phys.org" else lookback
        print(f"RSS {source}: {len(feed.entries)} Einträge", flush=True)
        for entry in feed.entries:
            stamp = entry.get("published_parsed") or entry.get("updated_parsed")
            if stamp and now - calendar.timegm(stamp) > source_days * 86400:
                continue
            title = entry.get("title", "").strip()
            link = normalisiere_url(entry.get("link", ""))
            text = re.sub(r"<[^>]+>", " ", entry.get("summary", "")).strip()
            if title and link:
                candidates.setdefault(link, {"quelle": source, "titel": title,
                    "url": link, "text": text[:5000] or title,
                    "news_datum": time.strftime("%Y-%m-%d", stamp) if stamp else ""})
    return list(candidates.values())


def main():
    if not os.environ.get("ANTHROPIC_API_KEY"):
        sys.exit("Fehler: ANTHROPIC_API_KEY ist nicht gesetzt.")
    candidates = hole_kandidaten()
    if os.environ.get("NEWS_JOURNAL_PILOT") == "1":
        for issn in JOURNALS:
            candidates.extend(hole_journal_kandidaten(issn=issn))
        candidates.extend(hole_breite_fachpublikationen())
    print(f"{len(candidates)} frische Meldungen; zusätzlich werden offene Artikel erneut bearbeitet.")
    limit = int(os.environ.get("NEWS_MAX_ARTICLES", "0"))
    if limit < 0: raise ValueError("NEWS_MAX_ARTICLES muss mindestens 0 sein")
    options = {"max_articles": limit} if limit else {}
    if os.environ.get("NEWS_JOURNAL_PILOT") == "1":
        options["journal_refresher"] = refresh_journal_candidate
    return news_pipeline.run(candidates, **options)


if __name__ == "__main__":
    main()
