"""WNBF Germany (natural) — wnbf-germany.de.

Only a few shows a year. The site menu links each competition page (/de/competitions/<slug>); a page
has the date under "WANN?" ("SONNTAG, 1. November 2026") and the venue under "WO?". No results online.
"""

from __future__ import annotations

import datetime as dt
import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from ..http import PoliteClient
from ..models import UpcomingEvent
from ..util import city_country, clean, slugify

BASE = "https://www.wnbf-germany.de/de"
SOURCE = "wnbf-germany.de"
_MONTHS = ["januar", "februar", "märz", "april", "mai", "juni", "juli", "august",
           "september", "oktober", "november", "dezember"]
_DATE = re.compile(r"(\d{1,2})\.\s*(" + "|".join(_MONTHS) + r")\s+(\d{4})", re.I)


def list_competitions(page_html: str) -> list[tuple[str, str]]:
    """[(url, name)] from the site menu."""
    soup = BeautifulSoup(page_html, "html.parser")
    out: dict[str, str] = {}
    for a in soup.select('a[href*="/competitions/"]'):
        name = clean(a.get_text(" "))
        url = urljoin(BASE + "/", a["href"])
        if name and url not in out:
            out[url] = name
    return list(out.items())


def _title(name: str) -> str:
    return name.title() if name.isupper() else name


def parse_competition(page_html: str, url: str, menu_name: str) -> UpcomingEvent | None:
    soup = BeautifulSoup(page_html, "html.parser")
    lines = [clean(l) for l in soup.get_text("\n").split("\n") if clean(l)]
    text = "\n".join(lines)
    when = re.search(r"WANN\?\s*\n(.+)", text)
    m = _DATE.search(when.group(1)) if when else None
    m = m or _DATE.search(text)
    if not m:
        return None
    start = dt.date(int(m.group(3)), _MONTHS.index(m.group(2).lower()) + 1, int(m.group(1))).isoformat()
    where = re.search(r"WO\?\s*\n(.+)", text)
    venue = clean(where.group(1)) if where else None
    city, country = city_country(venue)
    h1 = next((clean(h.get_text(" ")) for h in soup.select("h1") if clean(h.get_text(" "))), None)
    name = _title(h1 or menu_name)
    return UpcomingEvent(
        id=f"{SOURCE}:{start}:{slugify(name)}", name=name, start_date=start, end_date=None,
        city=city, country=country, venue=venue, federation="WNBF Germany", category="Natural",
        url=url, source=SOURCE,
    )


def fetch_upcoming(client: PoliteClient) -> list[UpcomingEvent]:
    today = dt.date.today().isoformat()
    events = []
    for url, name in list_competitions(client.get(BASE).text):
        ev = parse_competition(client.get(url).text, url, name)
        if ev and ev.start_date >= today:
            events.append(ev)
    return events
