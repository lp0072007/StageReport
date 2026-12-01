"""GNBF (German Natural Bodybuilding & Fitness Federation) — gnbf.net.

Schedule: the site runs "Modern Events Calendar". /mec-events-sitemap.xml lists every event page with a
lastmod date; each page has schema.org JSON-LD (startDate, endDate, location). GNBF also lists the
international INBA/PNBA natural shows it is affiliated with. Parsed events are cached in
data/state/gnbf_events.json and a page is only refetched when its lastmod changes.

Results: GNBF posts results as images, so we only list the results posts (/category/ergebnisse-de/)
and link to them ("external" results).
"""

from __future__ import annotations

import datetime as dt
import json
import logging
import re
from pathlib import Path

from bs4 import BeautifulSoup

from ..http import PoliteClient
from ..models import ContestResult, UpcomingEvent, to_dict
from ..util import city_country, clean, country_in, slugify

BASE = "https://gnbf.net"
SITEMAP = BASE + "/mec-events-sitemap.xml"
RESULTS = BASE + "/category/ergebnisse-de/"
SOURCE = "gnbf.net"
log = logging.getLogger("stagereport")

_NOT_A_SHOW = re.compile(r"workshop|mitgliedertraining|seminar|lehrgang|kampfrichter|/events/?$", re.I)
_STALE_DAYS = 400  # events not edited for this long are past shows; don't fetch them
PARSER_VERSION = 2  # bump when parse_event changes, so cached events are re-read


def parse_sitemap(xml: str) -> list[tuple[str, str]]:
    """[(url, lastmod)] for show pages (workshops and the listing page left out)."""
    out = []
    for block in re.findall(r"<url>(.*?)</url>", xml, re.S):
        loc = re.search(r"<loc>\s*([^<]+?)\s*</loc>", block)
        mod = re.search(r"<lastmod>\s*([^<]+?)\s*</lastmod>", block)
        if loc and not _NOT_A_SHOW.search(loc.group(1)):
            out.append((loc.group(1), mod.group(1) if mod else ""))
    return out


def parse_event(page_html: str, url: str) -> UpcomingEvent | None:
    soup = BeautifulSoup(page_html, "html.parser")
    data = None
    for sc in soup.select('script[type="application/ld+json"]'):
        try:
            obj = json.loads(sc.string or "")
        except ValueError:
            continue
        if isinstance(obj, dict) and obj.get("@type") == "Event":
            data = obj
            break
    if not data or not data.get("startDate"):
        return None
    h1 = soup.select_one("h1")
    name = clean(h1.get_text(" ")) if h1 else clean(data.get("name", ""))
    if not name:
        return None
    place = data.get("location") or {}
    venue = clean(place.get("name", "")) if isinstance(place, dict) else None
    # GNBF also lists foreign INBA/PNBA shows: country from the venue ("Japan", "Türkei"), else the
    # show name ("Dutch Championships"), else Germany only for GNBF's own shows.
    city, country = city_country(venue or None, default_country=None)  # "Gaziantep, Türkei" -> Gaziantep, Turkey
    country = country or country_in(name) or ("Germany" if "gnbf" in name.lower() else None)
    start = data["startDate"][:10]
    end = (data.get("endDate") or "")[:10] or None
    return UpcomingEvent(
        id=f"{SOURCE}:{start}:{slugify(name)}",
        name=name, start_date=start, end_date=end if end != start else None,
        city=city, country=country, venue=venue,
        federation="GNBF" if "gnbf" in name.lower() else "INBA/PNBA",
        category="Natural", url=url, source=SOURCE,
    )


def fetch_upcoming(client: PoliteClient, data_dir: Path) -> list[UpcomingEvent]:
    cache_path = data_dir / "state" / "gnbf_events.json"
    cache: dict = json.loads(cache_path.read_text(encoding="utf-8")) if cache_path.exists() else {}
    today = dt.date.today()
    events: list[UpcomingEvent] = []
    try:
        for url, lastmod in parse_sitemap(client.get(SITEMAP).text):
            cached = cache.get(url)
            if cached and cached.get("lastmod") == lastmod and cached.get("v") == PARSER_VERSION:
                ev = cached.get("event")
            else:
                if lastmod and (today - dt.date.fromisoformat(lastmod[:10])).days > _STALE_DAYS:
                    continue
                try:
                    parsed = parse_event(client.get(url).text, url)
                except Exception as e:
                    log.warning("gnbf failed %s: %s", url, e)
                    continue
                ev = to_dict(parsed) if parsed else None
                cache[url] = {"lastmod": lastmod, "v": PARSER_VERSION, "event": ev}
            if ev and (ev.get("end_date") or ev["start_date"]) >= today.isoformat():
                events.append(UpcomingEvent(**ev))
    finally:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(json.dumps(cache, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return events


# ---------------------------------------------------------------- results (links only)

def parse_results_page(page_html: str) -> list[ContestResult]:
    soup = BeautifulSoup(page_html, "html.parser")
    out: list[ContestResult] = []
    for art in soup.select("article"):
        a = art.select_one("h2 a[href], .entry-title a[href]")
        if not a:
            continue
        title = clean(re.sub(r"^Ergebnisse (?:der|des|vom)\s+", "", clean(a.get_text(" ")), flags=re.I))
        excerpt = clean(art.get_text(" "))
        m = re.search(r"Datum:\s*(\d{1,2})\.(\d{1,2})\.(\d{4})", excerpt)
        published = art.select_one(".published, time")
        if not m and published:
            m = re.search(r"(\d{1,2})\.(\d{1,2})\.(\d{4})", published.get_text())
        if not m:
            continue
        date = dt.date(int(m.group(3)), int(m.group(2)), int(m.group(1))).isoformat()
        loc = re.search(r"Ort:\s*(.+?)(?:\s*\||\s*\.\.\.|\s+Veranstalter|\s+Datum|$)", excerpt)
        city, country = city_country(loc.group(1) if loc else None)
        parts = [clean(p) for p in loc.group(1).split(",")] if loc else []
        parts = [p for p in parts if p.lower() not in ("germany", "deutschland")]
        if parts:
            city = parts[-1].split()[-1]  # "Stadthalle Walsrode" -> "Walsrode"
        if city and (re.search(r"\d", city) or "mehr lesen" in city):
            city = None  # excerpt cut off mid-address
        year = int(date[:4])
        out.append(ContestResult(
            id=f"{year}/gnbf_{date.replace('-', '_')}_{slugify(title)[:60].rstrip('_')}",
            name=title, date=date, year=year, org="gnbf",
            federation="GNBF" if "gnbf" in title.lower() else "INBA/PNBA",
            url=a["href"], source=SOURCE, divisions=[], location=city, country=country, external=True,
        ))
    return out


def fetch_results_pages(client: PoliteClient, max_pages: int = 10):
    """Yield results posts page by page (newest first)."""
    for page in range(1, max_pages + 1):
        url = RESULTS if page == 1 else f"{RESULTS}page/{page}/"
        try:
            posts = parse_results_page(client.get(url).text)
        except Exception as e:
            log.info("gnbf results page %d: %s", page, e)
            return
        if not posts:
            return
        yield posts
