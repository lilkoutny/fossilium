# Fossilium – Anleitung: Seite online stellen & tägliche Paläo-News

## Was ist im Paket?

| Datei | Zweck |
|---|---|
| `index.html`, `en/index.html` | Generierte deutsche und englische Startseite |
| `news.json` | Die aktuellen News – wird täglich automatisch überschrieben |
| `news-archiv.json` | Alle bisher veröffentlichten Meldungen; neue Einträge werden dauerhaft ergänzt |
| `hole_news.py` | Skript: holt RSS-Meldungen, fasst sie per Claude API zusammen |
| `.github/workflows/news.yml` | GitHub-Action: führt das Skript jeden Morgen aus |
| `bilder/` | Hier kommen deine Blender-Renders rein |

## Schritt 1: GitHub-Konto und Repository

1. Konto anlegen auf https://github.com (kostenlos).
2. Neues Repository erstellen: Name z.B. `fossilium`, Sichtbarkeit **Public**.
3. Alle Dateien aus diesem Paket hochladen ("Add file → Upload files").
   Wichtig: Die Ordnerstruktur beibehalten – `news.yml` muss unter
   `.github/workflows/news.yml` liegen. Am einfachsten: das ZIP lokal
   entpacken und den gesamten Inhalt hochladen.

## Schritt 2: Website aktivieren (GitHub Pages)

1. Im Repository: **Settings → Pages**.
2. Bei "Source": Branch `main`, Ordner `/ (root)` wählen → **Save**.
3. Nach 1–2 Minuten ist die Seite erreichbar unter:
   `https://DEINNAME.github.io/fossilium/`

## Schritt 3: Claude-API-Schlüssel hinterlegen

1. Konto anlegen auf https://platform.claude.com und einen API-Schlüssel
   erstellen (kleines Guthaben aufladen; das Skript nutzt das günstigste
   Modell – die Kosten liegen bei wenigen Cent pro Monat).
2. Im GitHub-Repository: **Settings → Secrets and variables → Actions →
   New repository secret**.
3. Name: `ANTHROPIC_API_KEY` – Wert: dein Schlüssel → **Add secret**.

## Schritt 4: News-Automatik testen

Auf der Startseite erscheinen die vier neuesten verfügbaren Meldungen. Der Button **Alle Meldungen anzeigen** öffnet das vollständige Archiv, nach Datum absteigend sortiert. Bereits angezeigte Beiträge bleiben im Archiv, auch wenn der tägliche Feed später andere Themen liefert. Die vorhandene Versionshistorie wurde als Ausgangsbestand übernommen; `scripts/build-news-archive.py` kann diesen Bestand aus der Git-Historie reproduzieren.

1. Im Repository auf den Tab **Actions** klicken.
2. Links "Paläo-News aktualisieren" wählen → **Run workflow**.
3. Nach ca. einer Minute sollte der Lauf grün sein und `news.json`
   frische Meldungen enthalten. Ab jetzt läuft das jeden Morgen
   automatisch (5:00 UTC – Uhrzeit änderbar in `news.yml`, Zeile `cron`).

## Die beiden Sprachfassungen bearbeiten

Die deutsche Seite liegt auf `/`, die englische auf `/en/`. Das Sprachmenü
verlinkt die gleiche Seite in der anderen Sprache. Beide nutzen dieselben
Bilder und dieselben Quellen. Für redaktionelle Änderungen gilt dieser Ablauf.

1. Neue Dinos in `locales/dinodex.json` mit gemeinsamen Koordinaten, Quellen
   und Bildpfad sowie vollständigen Feldern in `de` und `en` ergänzen.
   In `name` steht für beide Sprachen der anhand einer Fachquelle geprüfte
   wissenschaftliche Artname, etwa `Triceratops horridus`. Auch im Profiltext
   den Artnamen ausschreiben. Die `id` für bestehende Links bleibt unverändert.
   Der Build prüft die Schreibform aus Gattungsname und Artepitheton.
   Ganztierbilder liegen in `bilder/`, Porträts in `bilder/portraits/`.
   Neue Porträts bei `PORTRAITS` in `locales/home.html.in` registrieren.
   Ohne eigenes Porträt legt `kopfAusschnitt` im Dino-Eintrag den Kopf für die
   Vorschau fest. Die drei Werte sind linke und obere Kante und Breite in Pixeln
   des Originalbilds. Das Seitenverhältnis beträgt 16∶9. Die Lupe öffnet immer
   das ganze Tier aus `bild` und lädt, falls vorhanden, `bildGross` nach.
2. Die Vorlage für Karte, Suche und Nachrichten liegt in `locales/home.html.in`.
   Die Platzhalter beziehen sich auf Sprachpaare in `locales/ui.json`.
3. Langartikel in `publikationen/artikel.json` enthalten unter `en` Titel,
   Vorspann und alle Abschnitte auf Englisch. Die übrigen Angaben gelten
   für beide Fassungen. Bildtexte, Kennzahlen und Quellenhinweise stehen in
   `locales/references.en.json`. Frühere Meldungen mit eigenem Kartentext
   sind in `locales/news-legacy.json` übersetzt. Die Sichtbarkeitsfilter gelten
   weiterhin für beide Sprachen.
4. Im Repo mit Python ab 3.10 `python -m publikationen.build_site` ausführen.
   Anschließend `python -m publikationen.build_site --check` und
   `python -m unittest discover -s tests` ausführen. Quellen und generierte
   Dateien einschließlich `en/` gemeinsam einchecken. Die erstellten
   HTML-Seiten werden beim nächsten Durchlauf neu erzeugt.
5. Nach der Bereitstellung auf der öffentlichen Seite den Sprachwechsel
   in der Übersicht, im Steckbrief und im verlinkten Artikel testen.

Der News-Lauf fordert beide Sprachen in derselben Claude-Antwort an.
Unvollständige Fassungen bleiben zur Nachprüfung in der Warteschlange.
Für den Sprachwechsel im Browser entstehen keine API-Aufrufe.

## Häufige Stolpersteine

- **News-Bereich zeigt nur den Hinweistext:** Lokal per Doppelklick geöffnet
  kann die Seite `news.json` nicht laden – online (GitHub Pages) klappt es.
- **Action schlägt fehl mit Key-Fehler:** Secret-Name muss exakt
  `ANTHROPIC_API_KEY` lauten.
- **Keine neuen Meldungen:** An ruhigen Tagen liefern die Feeds wenig –
  das Skript lässt die alten News dann einfach stehen.
- **Quellen ändern:** Liste `FEEDS` oben in `hole_news.py` – dort kannst du
  RSS-Feeds ergänzen (z.B. von Museen oder Fachblogs).
