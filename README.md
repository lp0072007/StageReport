# StageReport

Bodybuilding competition calendar and results: upcoming shows, past shows, winners and full placings.

## Layout

| Folder | What |
| --- | --- |
| `scraper/` | Python scraper that collects schedules and results |
| `data/` | JSON output; the website reads this |
| `.github/workflows/scrape.yml` | Runs the scraper every Monday and commits new data |

## Data sources

| Source | Gives us | Federations |
| --- | --- | --- |
| ifbbpro.com (events JSON API) | Upcoming shows | IFBB Pro League |
| contests.npcnewsonline.com | Full placings, 2011 to today | IFBB Pro League, NPC, NPC Worldwide, CPA |

Planned: IFBB Elite Pro, WNBF and European federations, one module each in `scraper/stagereport_scraper/sources/`.

The scraper is polite on purpose: it follows each site's `robots.txt`, waits at least 10 s between requests to the same site, and only fetches contests it hasn't saved yet.

## Run it locally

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
