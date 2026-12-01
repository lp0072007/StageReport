"""NAC Germany (National Amateur Body-Building Association) — nac-germany.de.

Schedule: termine.html, one `.event` per show with <time datetime>, a title link and `p.location`.
Results:  meisterschaften.html?year=YYYY lists shows; each details page has plain paragraphs:

    <p>Body Master I (over 60)</p>      <- class heading
    <p>1. Udo Haase</p>                 <- placings
    <p>(Ralph Becker-Heins, Jens Dörrie)</p>   <- unplaced finishers
"""

from __future__ import annotations

import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from ..http import PoliteClient
from ..models import ContestClass, ContestResult, Division, Placing, UpcomingEvent
from ..util import city_country, clean, slugify, split_division

BASE = "https://www.nac-germany.de/"
SOURCE = "nac-germany.de"
FEDERATION = "NAC"


def _title(a) -> str:
    # link title is "Name (Samstag, 01.05.2027, 15:00–20:00)"; the link text may be empty
    t = clean(a.get_text(" ")) or clean(re.sub(r"\s*\([^()]*\)\s*$", "", a.get("title", "")))
    return t


# ---------------------------------------------------------------- schedule

def parse_schedule(page_html: str) -> list[UpcomingEvent]:
    soup = BeautifulSoup(page_html, "html.parser")
    events: list[UpcomingEvent] = []
    for ev in soup.select(".event"):
        t = ev.select_one("time[datetime]")
        links = [a for a in ev.select("a[href]") if _title(a)]
        if not t or not links:
            continue
        a = links[0]
        name = _title(a)
        start = t["datetime"][:10]
        loc_el = ev.select_one(".location")
        loc = clean(re.sub(r"^Ort:\s*", "", loc_el.get_text(" "))) if loc_el else None
        city, country = city_country(loc)
        events.append(UpcomingEvent(
            id=f"{SOURCE}:{start}:{slugify(name)}",
            name=name, start_date=start, end_date=None, city=city, country=country,
            venue=loc, federation=FEDERATION, category="Amateur",
            url=urljoin(BASE, a["href"]), source=SOURCE,
        ))
    return events


def fetch_upcoming(client: PoliteClient) -> list[UpcomingEvent]:
    return parse_schedule(client.get(BASE + "termine.html").text)


# ---------------------------------------------------------------- results

def parse_year_list(page_html: str) -> list[tuple[str, str, str]]:
    """[(details url, name, iso date)] from meisterschaften.html?year=YYYY."""
    soup = BeautifulSoup(page_html, "html.parser")
    out: list[tuple[str, str, str]] = []
    for ev in soup.select(".event"):
        t = ev.select_one("time[datetime]")
        a = next((a for a in ev.select('a[href*="details"]') if _title(a)), None)
        if t and a:
            out.append((urljoin(BASE, a["href"]), _title(a), t["datetime"][:10]))
    return out


def parse_details(page_html: str, *, url: str, name: str | None = None, date: str | None = None) -> ContestResult | None:
    soup = BeautifulSoup(page_html, "html.parser")
    ev = soup.select_one(".event") or soup
    if not date:
        t = ev.select_one("time[datetime]")
        date = t["datetime"][:10] if t else None
    if not name:
        a = ev.select_one("h2 a[title]")
        name = _title(a) if a else None
    if not date or not name:
        return None
    loc_el = ev.select_one(".location")
    venue = clean(loc_el.get_text(" ")) if loc_el else None
    city, country = city_country(venue)

    divisions: dict[str, Division] = {}
    current: ContestClass | None = None
    for p in ev.select(".ce_text p"):
        text = clean(p.get_text(" "))
        if not text:
            continue
        m = re.match(r"^(\d+)\.\s*(.+)$", text)
        if m and current is not None:
            athlete = clean(re.sub(r"[*.\s]+$", "", m.group(2)))
            if athlete:
                current.placings.append(Placing(place=int(m.group(1)), athlete=athlete, athlete_id=None, url=None))
            continue
        if text.startswith("(") and current is not None:
            for n in re.split(r"[,.;]\s*", text.strip("() ")):
                n = clean(re.sub(r"\b(DNF|DQ|DSQ)\b|\*", "", n))
                if n and not n.isdigit():
                    current.placings.append(Placing(place=None, athlete=n, athlete_id=None, url=None))
            continue
        if len(text) > 70 or re.search(r"\d{2}\.\d{2}\.\d{4}", text):
            continue  # a note, not a class heading
        div_name, cls_name, cls_slug = split_division(text)
        div = divisions.setdefault(div_name, Division(name=div_name))
        current = next((c for c in div.classes if c.slug == cls_slug), None)
        if current is None:
            current = ContestClass(slug=cls_slug, name=cls_name)
            div.classes.append(current)

    divs = []
    for d in divisions.values():
        d.classes = [c for c in d.classes if any(p.place for p in c.placings)]
        if d.classes:
            divs.append(d)
    if not divs:
        return None
    year = int(date[:4])
    return ContestResult(
        id=f"{year}/nac_{date.replace('-', '_')}_{slugify(name)}", name=name, date=date, year=year,
        org="nac", federation=FEDERATION, url=url, source=SOURCE, divisions=divs,
        location=city or venue, country=country,
    )


def list_year(client: PoliteClient, year: int) -> list[tuple[str, str, str]]:
    return parse_year_list(client.get(BASE + "meisterschaften.html", params={"year": year}).text)


def fetch_details(client: PoliteClient, url: str, name: str, date: str) -> ContestResult | None:
    return parse_details(client.get(url).text, url=url, name=name, date=date)
