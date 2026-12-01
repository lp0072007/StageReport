"""Data shapes written to data/*.json. The website reads these."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass
class UpcomingEvent:
    id: str                 # "<source>:<source id>"
    name: str
    start_date: str         # ISO date, YYYY-MM-DD
    end_date: str | None
    city: str | None
    country: str | None
    venue: str | None
    federation: str         # e.g. "IFBB Pro League"
    category: str | None    # e.g. "IFBB Pro League PRO", "Natural PRO"
    url: str                # where the info came from
    source: str


@dataclass
class Placing:
    place: int | None       # None for award-style lists (e.g. "earned pro card")
    athlete: str
    athlete_id: str | None  # source's athlete id, stable across contests
    url: str | None
    club: str | None = None  # gym / team / home town, when the source lists it


@dataclass
class ContestClass:
    slug: str               # "open", "class-a", "overall-winner", ...
    name: str
    placings: list[Placing] = field(default_factory=list)


@dataclass
class Division:
    name: str               # "Men's Bodybuilding", "Bikini", ...
    classes: list[ContestClass] = field(default_factory=list)

    def winner(self) -> str | None:
        """Overall winner, else 1st in the Open class, else 1st of the only class."""
        for c in self.classes:
            if "overall" in c.slug and c.placings:
                return c.placings[0].athlete
        main = [c for c in self.classes if c.slug == "open"] or (self.classes if len(self.classes) == 1 else [])
        for c in main:
            for p in c.placings:
                if p.place == 1:
                    return p.athlete
        return None


@dataclass
class ContestResult:
    id: str                 # "<year>/<slug>"
    name: str
    date: str | None        # ISO date
    year: int
    org: str                # "ifbb", "npc", "npcw", "cpa"
    federation: str
    url: str
    source: str
    divisions: list[Division] = field(default_factory=list)
    location: str | None = None   # city or venue
    country: str | None = None
    external: bool = False        # results only viewable on the source site (e.g. posted as images)

    def summary(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "date": self.date,
            "org": self.org,
            "federation": self.federation,
            "location": self.location,
            "country": self.country,
            "external": self.external,
            "url": self.url,
            "athletes": sum(len(c.placings) for d in self.divisions for c in d.classes),
            "winners": self.winners(),
        }

    def winners(self) -> list[dict]:
        """Division winners first; then, for divisions split into classes with no overall, each class winner."""
        main, per_class = [], []
        for d in self.divisions:
            w = d.winner()
            if w:
                main.append({"division": d.name, "athlete": w})
                continue
            for c in d.classes:
                first = next((p.athlete for p in c.placings if p.place == 1), None)
                if first:
                    per_class.append({"division": f"{d.name} · {c.name}", "athlete": first})
        return main + per_class


def to_dict(obj) -> dict:
    return asdict(obj)


def contest_from_dict(d: dict) -> ContestResult:
    divisions = [
        Division(
            name=dv["name"],
            classes=[
                ContestClass(slug=c["slug"], name=c["name"], placings=[Placing(**p) for p in c["placings"]])
                for c in dv["classes"]
            ],
        )
        for dv in d.get("divisions", [])
    ]
    return ContestResult(**{**d, "divisions": divisions})
