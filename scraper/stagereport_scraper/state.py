"""Remembers which source pages/files were already checked, so we don't refetch them every run.

Stored in data/state/<source>.json as {url: {"status": "ok"|"empty"|"error", "id": ..., "checked": "YYYY-MM-DD"}}.
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path


class SeenStore:
    def __init__(self, data_dir: Path, source: str):
        self.path = data_dir / "state" / f"{source}.json"
        self.items: dict[str, dict] = {}
        if self.path.exists():
            self.items = json.loads(self.path.read_text(encoding="utf-8"))

    def should_fetch(self, url: str, event_date: str | None = None, retry_days: int = 60) -> bool:
        """Fetch if never seen, or if it had no results yet and the show is recent (results may still come)."""
        item = self.items.get(url)
        if item is None:
            return True
        if item["status"] == "ok":
            return False
        if event_date:
            age = (dt.date.today() - dt.date.fromisoformat(event_date)).days
            return age <= retry_days
        return item["status"] == "error"

    def mark(self, url: str, status: str, contest_id: str | None = None) -> None:
        self.items[url] = {"status": status, "id": contest_id, "checked": dt.date.today().isoformat()}

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.items, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
