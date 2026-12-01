# StageReport

Bodybuilding competition calendar and results: upcoming shows, past shows, winners and full placings.

## Layout

| Folder | What |
| --- | --- |
| `web/` | The website: plain HTML/CSS/JS, no build step; reads `data/` |
| `scraper/` | Python scraper that collects schedules and results |
| `data/` | JSON output; the website reads this |
| `.github/workflows/scrape.yml` | Runs the scraper every Monday and commits new data |

## Data sources

| Source | Gives us | Federations |
| --- | --- | --- |
| ifbbpro.com (events JSON API) | Upcoming shows | IFBB Pro League |
| contests.npcnewsonline.com | Full placings, 2011 to today | IFBB Pro League, NPC, NPC Worldwide, CPA |
| dbfv.de | Upcoming shows + results PDFs (parsed with pypdf) | DBFV (Germany, IFBB) |
| nac-germany.de | Upcoming shows + results pages | NAC Germany |
| gnbf.net | Upcoming shows (event JSON-LD) + links to results posts | GNBF, plus the INBA/PNBA natural shows it lists |
| wnbf-germany.de | Upcoming shows | WNBF Germany |

Known gaps: some DBFV PDFs are scanned images or start lists (no placings to read); NAC posts only photos for many
shows; GNBF publishes results as images, so the site links to them instead of showing placings; WNBF Germany has no
results online.
`data/state/<source>.json` remembers which PDFs/pages were already checked so they aren't fetched again.

Planned: IFBB Elite Pro (ifbb.com blocks bots; needs permission or manual entry).

The scraper is polite on purpose: it follows each site's `robots.txt`, waits at least 10 s between requests to the same site, and only fetches contests it hasn't saved yet.

## View the website locally

```sh
python -m http.server 8000   # from the repo root
```

Then open http://localhost:8000/web/

## Run the scraper locally

```sh
cd scraper
pip install -r requirements.txt
python -m pytest -q
python -m stagereport_scraper upcoming                      # -> data/upcoming.json
python -m stagereport_scraper results --org ifbb --limit 5  # -> data/results/<year>/*.json
python -m stagereport_scraper results --year 2025           # a whole past year (slow: ~10 s per contest)
```

## Output

- `data/upcoming.json`: `{ updated, events: [{ name, start_date, city, country, federation, url, ... }] }`
- `data/results/<year>/index.json`: list of contests with date and division winners
- `data/results/<year>/<slug>.json`: one contest, with `divisions -> classes -> placings`
