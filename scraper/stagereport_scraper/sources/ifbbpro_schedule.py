"""Upcoming IFBB Pro League shows from ifbbpro.com.

The site runs WordPress "The Events Calendar", which exposes a public JSON API,
so no HTML scraping is needed here.
"""

from __future__ import annotations

import datetime as dt
import html

from ..http import PoliteClient
from ..models import UpcomingEvent

API = "https://www.ifbbpro.com/wp-json/tribe/events/v1/events"
SOURCE = "ifbbpro.com"


def parse_event(e: dict) -> UpcomingEvent:
    venue = e.get("venue") or {}
    if isinstance(venue, list):  # the API returns [] when there is no venue
        venue = {}
    categories = [c.get("name") for c in e.get("categories") or [] if c.get("name")]
    return UpcomingEvent(
        id=f"{SOURCE}:{e['id']}",
        name=html.unescape(e["title"]).strip(),
        start_date=(e.get("start_date") or "")[:10],
        end_date=(e.get("end_date") or "")[:10] or None,
        city=venue.get("city") or None,
        country=venue.get("country") or None,
        venue=html.unescape(venue["venue"]) if venue.get("venue") else None,
        federation="IFBB Pro League",
        category=categories[0] if categories else None,
        url=e.get("url") or "",
        source=SOURCE,
    )


def fetch_upcoming(client: PoliteClient, start: dt.date | None = None) -> list[UpcomingEvent]:
    start = start or dt.date.today()
    events: list[UpcomingEvent] = []
    page = 1
    while True:
        r = client.get(API, params={"start_date": start.isoformat(), "per_page": 50, "page": page})
        data = r.json()
        events.extend(parse_event(e) for e in data.get("events", []))
        if page >= int(data.get("total_pages") or 1):
            break
        page += 1
    return events
