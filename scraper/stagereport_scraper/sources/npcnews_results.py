"""Contest results (full placings) from contests.npcnewsonline.com.

Covers IFBB Pro League, NPC, NPC Worldwide (international incl. Europe) and CPA,
from 2011 to today. Page layout per contest:

    <table class="contest_table">
      <td> <h2 class="division-title">MEN'S BODYBUILDING</h2>
           <div class="competitor-class" data-slug="open">open</div>
           <a data-person="yes" data-parent="open" class="19544 open" href="..."><span> 1 </span> Name</a>
           ...
"""

from __future__ import annotations

import datetime as dt
import re

from bs4 import BeautifulSoup

from ..http import PoliteClient
from ..models import ContestClass, ContestResult, Division, Placing

BASE = "https://contests.npcnewsonline.com/contests"
SOURCE = "npcnewsonline.com"

ORGS = {
    "ifbb": "IFBB Pro League",
    "npc": "NPC",
    "npcw": "NPC Worldwide",
    "cpa": "CPA",
}


def _clean(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def _title(s: str) -> str:
    # "MEN'S CLASSIC PHYSIQUE" -> "Men's Classic Physique"; keep "212" as is.
    return " ".join(w if w.isdigit() else w[:1].upper() + w[1:].lower() for w in _clean(s).split(" "))


def parse_contest_list(page_html: str, year: int) -> list[str]:
    """Return contest slugs linked from a /contests/<year>/<org> page."""
    soup = BeautifulSoup(page_html, "html.parser")
    pat = re.compile(rf"/contests/{year}/([a-z0-9_]+)/?$")
    slugs: list[str] = []
    for a in soup.select("a[href]"):
        m = pat.search(a["href"])
        if m and m.group(1) not in ORGS and m.group(1) not in slugs:
            slugs.append(m.group(1))
    return slugs


def parse_date(text: str) -> str | None:
    try:
        return dt.datetime.strptime(_clean(text), "%B %d, %Y").date().isoformat()
    except ValueError:
        return None


def parse_contest(page_html: str, *, year: int, slug: str, org: str, url: str) -> ContestResult:
    soup = BeautifulSoup(page_html, "html.parser")  # lxml chokes on this site's nested <body>
    title = soup.select_one("h1.entry-title")
    date = soup.select_one("header.entry-header .entry-date")

    divisions: list[Division] = []
    for h2 in soup.select("h2.division-title"):
        cell = h2.parent
        for a in h2.select("a"):  # "back to top" link
            a.decompose()
        div = Division(name=_title(h2.get_text(" ", strip=True)))
        by_slug: dict[str, ContestClass] = {}
        for c in cell.select(".competitor-class"):
            cls = ContestClass(slug=c.get("data-slug") or _clean(c.text), name=_clean(c.text))
            by_slug[cls.slug] = cls
            div.classes.append(cls)
        for a in cell.select("a[data-person]"):
            parent = a.get("data-parent")
            if parent == "award" or parent not in by_slug:
                continue
            span = a.find("span")
            place_txt = _clean(span.text) if span else ""
            if span:
                span.extract()
            ids = [c for c in a.get("class", []) if c.isdigit()]
            by_slug[parent].placings.append(
                Placing(
                    place=int(place_txt) if place_txt.isdigit() else None,
                    athlete=_clean(a.get_text(" ")),
                    athlete_id=ids[0] if ids else None,
                    url=a.get("href"),
                )
            )
        div.classes = [c for c in div.classes if c.placings]
        if div.classes:
            divisions.append(div)

    return ContestResult(
        id=f"{year}/{slug}",
        name=_clean(title.text) if title else slug.replace("_", " ").title(),
        date=parse_date(date.text) if date else None,
        year=year,
        org=org,
        federation=ORGS.get(org, org),
        url=url,
        source=SOURCE,
        divisions=divisions,
    )


def list_contests(client: PoliteClient, year: int, org: str) -> list[str]:
    return parse_contest_list(client.get(f"{BASE}/{year}/{org}").text, year)


def fetch_contest(client: PoliteClient, year: int, slug: str, org: str) -> ContestResult:
    url = f"{BASE}/{year}/{slug}"
    return parse_contest(client.get(url).text, year=year, slug=slug, org=org, url=url)
