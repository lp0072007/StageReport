"""DBFV (Deutscher Bodybuilding und Fitness Verband, the IFBB's German federation) — dbfv.de.

Schedule: /termine/ has one <p> per show: "17.10.2026 | Int. Deutsche Jugend- Junioren & Masters Meisterschaft | Petersberg".
Results: /ergebnislisten/ links one PDF per show. Read with pypdf's layout mode, a PDF looks like:

    INT. BAYERISCHE MEISTERSCHAFT
    22.11.2026 - Gersthofen
    O F F I Z I E L L E   E R G E B N I S L I S T E
                     Männer Physique 1 - bis 175 cm
    Platz   Nr     Name                 Studio/Ort             RD1   RD2   RD3   Ergebnis
      1     103    Faridullah Hafizi    Team BLV / BY            5     5     0       5
"""

from __future__ import annotations

import datetime as dt
import io
import logging
import re

from bs4 import BeautifulSoup

from ..http import PoliteClient
from ..models import ContestClass, ContestResult, Division, Placing, UpcomingEvent
from ..util import clean, match_division, slugify, split_division

TERMINE = "https://www.dbfv.de/termine/"
ERGEBNISSE = "https://www.dbfv.de/ergebnislisten/"
SOURCE = "dbfv.de"
FEDERATION = "DBFV"
log = logging.getLogger("stagereport")

_DATE = r"(\d{1,2})\.(\d{1,2})\.(\d{4})"


def _iso(d: str, m: str, y: str) -> str | None:
    try:
        return dt.date(int(y), int(m), int(d)).isoformat()
    except ValueError:
        return None


# ---------------------------------------------------------------- schedule

def parse_schedule(page_html: str) -> list[UpcomingEvent]:
    soup = BeautifulSoup(page_html, "html.parser")
    events: list[UpcomingEvent] = []
    for p in soup.find_all("p"):
        first_line = clean(p.get_text("\n").split("\n")[0])
        parts = [clean(x) for x in first_line.split("|")]
        if len(parts) < 2:
            continue
        when = parts[0]
        dates = re.findall(_DATE, when)
        if not dates:
            continue
        end = _iso(*dates[-1])
        start = end
        if len(dates) >= 2:
            start = _iso(*dates[0])
        else:  # "08. – 11.04.2027"
            m = re.match(r"^(\d{1,2})\.\s*[-–]\s*" + _DATE, when)
            if m:
                start = _iso(m.group(1), m.group(3), m.group(4))
        if not start:
            continue
        name = parts[1]
        venue = parts[2] if len(parts) > 2 else None
        events.append(UpcomingEvent(
            id=f"{SOURCE}:{start}:{slugify(name)}",
            name=name,
            start_date=start,
            end_date=end if end != start else None,
            city=None,
            country="Germany",
            venue=venue,
            federation=FEDERATION,
            category="Amateur",
            url=TERMINE,
            source=SOURCE,
        ))
    return events


def fetch_upcoming(client: PoliteClient) -> list[UpcomingEvent]:
    today = dt.date.today().isoformat()
    return [e for e in parse_schedule(client.get(TERMINE).text) if (e.end_date or e.start_date) >= today]


# ---------------------------------------------------------------- results

def list_result_pdfs(page_html: str) -> list[str]:
    soup = BeautifulSoup(page_html, "html.parser")
    urls: list[str] = []
    for a in soup.select('a[href$=".pdf"], a[href$=".PDF"]'):
        u = a["href"].replace("http://", "https://")
        if re.search(r"ergebnis", u, re.I) and u not in urls:
            urls.append(u)
    return urls


def pdf_lines(pdf_bytes: bytes) -> list[str]:
    from pypdf import PdfReader  # imported here so the rest works without pypdf

    reader = PdfReader(io.BytesIO(pdf_bytes))
    lines: list[str] = []
    for page in reader.pages:
        text = page.extract_text(extraction_mode="layout") or ""
        lines.extend(l.rstrip() for l in text.splitlines() if l.strip())
    return lines


_BOILER = re.compile(r"(e\.\s?V\.|O F F I Z I E L L E|ERGEBNISLISTE|^\s*Σ\s*=|^\s*Seite\s+\d+)", re.I)
# Column headers, incl. wrapped ones like "Größe" under "Gewicht/".
_COLUMN_WORDS = re.compile(
    r"^(platz|nr\.?|start|startnr\.?|name|vorname|studio/ort|studio|ort|wohnort|bundesland|lizenz|geboren|gewicht/?|größe|"
    r"r(?:d)?\d(?:x\d?)?|summe|ergebnis|platzziffer|/|\s)+$", re.I)
_MONTHS = {m: i for i, m in enumerate(["januar", "februar", "märz", "april", "mai", "juni", "juli", "august",
                                       "september", "oktober", "november", "dezember"], 1)}
# "22.11.2026 - Gersthofen" | "28.11.2026, WIESLOCH" | "7. Mai 2005 in Germering"
_DATE_LOC = re.compile(r"^\s*" + _DATE + r"\s*(?:[-–,]|\bin\b)\s*(.+?)\s*$", re.I)
_DATE_LOC_WORD = re.compile(r"^\s*(\d{1,2})\.\s*([A-Za-zä]+)\s+(\d{4})(?:\s+in\s+(.+?))?\s*$", re.I)


def _find_date(lines: list[str]) -> tuple[int, str, str | None] | None:
    for i, line in enumerate(lines[:15]):
        m = _DATE_LOC.match(line)
        if m and _iso(m.group(1), m.group(2), m.group(3)):
            return i, _iso(m.group(1), m.group(2), m.group(3)), clean(m.group(4))
        m = _DATE_LOC_WORD.match(line)
        if m and m.group(2).lower() in _MONTHS:
            iso = _iso(m.group(1), str(_MONTHS[m.group(2).lower()]), m.group(3))
            if iso:
                return i, iso, clean(m.group(4)) if m.group(4) else None
    return None


def _nice(title: str) -> str:
    if not title.isupper():
        return title
    t = re.sub(r"\bInt\b\.?", "Int.", title.title())
    t = re.sub(r"\b(Cm|Kg|Bis|Über|Ab|Und|Jahre)\b", lambda m: m.group(1).lower(), t)
    return re.sub(r"\b(Ii|Iii|Iv|Vi)\b", lambda m: m.group(1).upper(), t)


def _name_club(rest_text: str) -> tuple[str, str | None] | None:
    """'Faridullah Hafizi   / Team BLV, BY   /   7  6  0  0   6' -> ('Faridullah Hafizi', 'Team BLV, BY')"""
    rest = [t for t in re.split(r"\s{2,}", rest_text.strip()) if t.strip("/ ")]
    while rest and re.fullmatch(r"[\d\s/]+", rest[-1]):
        rest.pop()
    if not rest or re.search(r"\d", rest[0]):
        return None
    return clean(rest[0]), clean(" ".join(rest[1:]).strip("/ ")) or None


def _row(line: str) -> tuple[int, str, str | None] | None:
    """'  1   136  Faridullah Hafizi   / Team BLV, BY  ...' -> (1, 'Faridullah Hafizi', 'Team BLV, BY')"""
    m = re.match(r"^\s*(\d+)\s+(\d+)\s+(\D.*)$", line)
    if not m:
        return None
    nc = _name_club(m.group(3))
    return (int(m.group(1)), *nc) if nc else None


def _overall_row(line: str) -> tuple[str, str | None] | None:
    """Overall-winner sections list only start number + name: '   159  Patrick Bergmiller   /'."""
    m = re.match(r"^\s*\d+\s+(\D.*)$", line)
    return _name_club(m.group(1)) if m else None


def parse_result_lines(lines: list[str], *, pdf_url: str) -> ContestResult | None:
    """Turn the PDF's text lines into a ContestResult. Returns None if no date/placings found.

    A new class starts wherever placings restart (place not higher than the previous row);
    its name is the last real text line before that row.
    """
    found = _find_date(lines)
    if not found:
        return None
    date_idx, date, location = found
    if location and location.isupper():
        location = location.title()
    title_parts = []
    for prev in reversed(lines[:date_idx]):  # title may span several lines
        if _BOILER.search(prev) or len(title_parts) == 3:
            break
        title_parts.insert(0, clean(prev))
    title = _nice(" ".join(title_parts)) if title_parts else "DBFV Meisterschaft"
    page_header = {clean(l) for l in lines[: date_idx + 1]}  # repeats at the top of every page

    divisions: dict[str, Division] = {}
    current: ContestClass | None = None
    last_place = 0
    heading: str | None = None
    for line in lines:
        text = clean(line)
        row = _row(line)
        if not row and heading and re.search(r"gesamt|overall", heading, re.I):
            overall = _overall_row(line)
            if overall:
                row = (1, *overall)
        if row:
            place, athlete, club = row
            if current is None or (place <= last_place and heading):
                if not heading:
                    continue
                div_name, cls_name, cls_slug = split_division(_nice(heading))
                if cls_slug == "overall":
                    div_name = match_division(div_name, list(divisions)) or _nice(div_name)
                div = divisions.setdefault(div_name, Division(name=div_name))
                current = next((c for c in div.classes if c.slug == cls_slug), None)
                if current is None:
                    current = ContestClass(slug=cls_slug, name=cls_name)
                    div.classes.append(current)
                heading = None
            current.placings.append(Placing(place=place or None, athlete=athlete, athlete_id=None, url=None, club=club))
            last_place = place
            continue
        if (text in page_header or _BOILER.search(line) or _COLUMN_WORDS.match(text)
                or re.fullmatch(r"[\d\s/]+", text) or len(text) > 80):
            continue
        heading = text

    divs = [d for d in divisions.values() if any(c.placings for c in d.classes)]
    for d in divs:
        d.classes = [c for c in d.classes if c.placings]
    if not divs:
        return None
    year = int(date[:4])
    name = title
    slug = f"dbfv_{date.replace('-', '_')}_{slugify(name)}"
    return ContestResult(
        id=f"{year}/{slug}", name=name, date=date, year=year, org="dbfv", federation=FEDERATION,
        url=pdf_url, source=SOURCE, divisions=divs, location=location, country="Germany",
    )


def fetch_result(client: PoliteClient, pdf_url: str) -> ContestResult | None:
    return parse_result_lines(pdf_lines(client.get(pdf_url).content), pdf_url=pdf_url)
