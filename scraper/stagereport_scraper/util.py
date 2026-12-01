"""Small helpers shared by the sources."""

from __future__ import annotations

import re
import unicodedata

_UMLAUTS = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "Ä": "ae", "Ö": "oe", "Ü": "ue", "ß": "ss"})

# Country names (German and English) that show up in venue texts and show names.
COUNTRIES_DE = {
    "deutschland": "Germany", "germany": "Germany", "german": "Germany",
    "österreich": "Austria", "austria": "Austria", "schweiz": "Switzerland", "switzerland": "Switzerland",
    "frankreich": "France", "france": "France", "italien": "Italy", "italy": "Italy", "italian": "Italy",
    "spanien": "Spain", "spain": "Spain", "niederlande": "Netherlands", "netherlands": "Netherlands",
    "holland": "Netherlands", "dutch": "Netherlands", "polen": "Poland", "poland": "Poland",
    "belgien": "Belgium", "belgium": "Belgium", "tschechien": "Czechia", "czechia": "Czechia",
    "ungarn": "Hungary", "hungary": "Hungary", "kroatien": "Croatia", "croatia": "Croatia",
    "dänemark": "Denmark", "denmark": "Denmark", "luxemburg": "Luxembourg", "luxembourg": "Luxembourg",
    "portugal": "Portugal", "griechenland": "Greece", "greece": "Greece", "türkei": "Turkey", "turkey": "Turkey",
    "slowakei": "Slovakia", "slovakia": "Slovakia", "rumänien": "Romania", "romania": "Romania",
    "aserbaidschan": "Azerbaijan", "azerbaijan": "Azerbaijan", "japan": "Japan", "mexiko": "Mexico",
    "mexico": "Mexico", "usa": "USA", "großbritannien": "UK", "england": "UK", "carrara": "Italy",
}


def slugify(text: str, sep: str = "_") -> str:
    """ASCII slug: 'Int. Süddeutsche Meisterschaft' -> 'int_sueddeutsche_meisterschaft'."""
    t = unicodedata.normalize("NFKD", text.translate(_UMLAUTS)).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", sep, t.lower()).strip(sep)


def clean(s: str) -> str:
    return re.sub(r"\s+", " ", s.replace("\xa0", " ")).strip()


def split_division(heading: str) -> tuple[str, str, str]:
    """Split a class heading into (division, class name, class slug).

    'Männer Physique 1 - bis 175 cm' -> ('Männer Physique', 'bis 175 cm', 'bis_175_cm')
    'Body Master I (over 60)'        -> ('Body Master', 'I (over 60)', 'i_over_60')
    'Männer Physique Gesamtwertung'  -> ('Männer Physique', 'Overall', 'overall')
    'Junioren'                       -> ('Junioren', 'Open', 'open')
    """
    h = clean(re.sub(r"\(\s*open\s*\)", "", heading, flags=re.I))  # "Master Bikini (open) - über 35"
    # typo'd Roman numerals: "Bodybuilding Il" / "Classic Physique l" -> "II" / "I"
    h = re.sub(r"\s([Il]{1,3})$", lambda m: " " + m.group(1).replace("l", "I"), h)
    # "Gesamtsieg", "Gesamtsieger", "Gesamtwertung", "Gesamtsiegerinnenstechen", "Overall winner"
    overall = r"\s*\*?\s*\b(gesamt\w*|overall(?: winner)?)\b\s*"
    m = re.search(overall, h, re.I)
    if m:
        # judges' vote tally "(5:3:1)" / "6:3", tie-break note, stray dashes and brackets
        h = re.sub(r"\(?\s*\d+(?:\s*:\s*\d+)+\s*\)?|\bnach stechen\b", " ", h, flags=re.I)
        m = re.search(overall, h, re.I)
        div = clean(h[: m.start()] + " " + h[m.end():]).strip("-–:()* ")
        return clean(div) or h, "Overall", "overall"
    if " - " in h or " – " in h:
        left, right = re.split(r"\s+[-–]\s+", h, maxsplit=1)
        div = re.sub(r"\s+\d+$", "", left).strip()
        return div, right, slugify(right) or "open"
    # weight/height/age classes: "Frauen bis 52 kg", "Männer Physique I bis 175 cm", "Master ab 40 Jahre"
    m = re.match(r"^(.*?)\s+((?:bis|über|unter|ab|plus|\+)\s*\d.*)$", h, re.I)
    if m and m.group(1):
        div = re.sub(r"\s+(?:I{1,3}|IV|V|VI{0,3}|\d+)$", "", m.group(1)).strip()
        return div, m.group(2), slugify(m.group(2))
    m = re.match(r"^(.*?)\s+((?:I{1,3}|IV|V|VI{0,3}|\d+)\b.*|\(.*\))$", h)
    if m and m.group(1):
        return m.group(1), m.group(2), slugify(m.group(2)) or "open"
    return h, "Open", "open"


def _words(name: str) -> set[str]:
    t = slugify(re.sub(r"\bBB\b", "Bodybuilding", name, flags=re.I), " ")
    t = t.replace("phyisque", "physique").replace("fittness", "fitness")
    return set(t.split()) - {"frauen", "maenner", "damen", "herren"}


def match_division(name: str, existing: list[str]) -> str | None:
    """Find the division an overall section belongs to, despite spelling differences.

    'MÄNNER PHYSIQUE' -> 'Männer Physique'; 'Classic BB' -> 'Classic Bodybuilding'; 'Frauen Figur' -> 'Fitness Figur'.
    """
    target = _words(name)
    if not target:
        return None
    exact = [e for e in existing if _words(e) == target]
    if exact:
        return exact[-1]
    close = [e for e in existing if _words(e) and (target <= _words(e) or _words(e) <= target)]
    # avoid Master/Junioren/Muscular sub-divisions unless the overall heading names them too
    plain = [e for e in close if not ({"master", "masters", "junioren", "muscular"} & (_words(e) - target))]
    return (plain or close or [None])[-1]


def city_country(location: str | None, default_country: str = "Germany") -> tuple[str | None, str]:
    """Best-effort city/country from a German venue string.

    'Fontane Kulturzentrum, Königshorster Straße 6, 13439 Berlin Reinickendorf' -> ('Berlin Reinickendorf', 'Germany')
    'Auxerre/Frankreich' -> ('Auxerre', 'France')
    """
    if not location:
        return None, default_country
    loc = clean(re.sub(r"^Ort:\s*", "", location))
    country = default_country
    for de, en in COUNTRIES_DE.items():
        if de in ("carrara", "german", "dutch"):
            if re.search(rf"\b{de}\b", loc, re.I):
                country = en  # a hint, but keep the word: it is part of the venue/city
            continue
        if re.search(rf"\b{de}\b", loc, re.I):
            country = en
            loc = clean(re.sub(rf"[/,(]?\s*\b{de}\b\)?", "", loc, flags=re.I))
    m = re.search(r"\b\d{5}\s+([^,]+)", loc)
    if m:
        return clean(m.group(1)), country
    parts = [p.strip() for p in re.split(r"[,/]", loc) if p.strip()]
    return (parts[-1] if parts else None), country


def country_in(text: str | None) -> str | None:
    """Country named in a show name, e.g. 'Natural Romania 2027' -> 'Romania', 'Dutch Championships' -> 'Netherlands'."""
    for word, en in COUNTRIES_DE.items():
        if text and re.search(rf"\b{word}\b", text, re.I):
            return en
    return None
