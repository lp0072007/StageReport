"""Polite HTTP client: respects robots.txt and per-host crawl delays."""

from __future__ import annotations

import time
import urllib.robotparser
from urllib.parse import urlparse

import requests

USER_AGENT = "StageReportBot/0.1"
DEFAULT_DELAY = 10.0  # seconds between requests to the same host


class Blocked(Exception):
    """robots.txt disallows this URL."""


class PoliteClient:
    def __init__(self, min_delay: float = DEFAULT_DELAY, timeout: float = 30.0):
        self.session = requests.Session()
        self.session.headers["User-Agent"] = USER_AGENT
        # We wait >=10 s between requests anyway; some small sites drop idle keep-alive
        # connections, which then fails as "SSL: UNEXPECTED_EOF". A fresh connection each time avoids that.
        self.session.headers["Connection"] = "close"
        self.min_delay = min_delay
        self.timeout = timeout
        self._robots: dict[str, urllib.robotparser.RobotFileParser] = {}
        self._last_hit: dict[str, float] = {}

    def _robots_for(self, host: str, scheme: str) -> urllib.robotparser.RobotFileParser:
        if host not in self._robots:
            rp = urllib.robotparser.RobotFileParser()
            try:
                r = self.session.get(f"{scheme}://{host}/robots.txt", timeout=self.timeout)
                rp.parse(r.text.splitlines() if r.ok else [])
            except requests.RequestException:
                rp.parse([])
            self._robots[host] = rp
            self._last_hit[host] = time.monotonic()
        return self._robots[host]

    def _wait(self, host: str, rp: urllib.robotparser.RobotFileParser) -> None:
        delay = max(self.min_delay, float(rp.crawl_delay(USER_AGENT) or 0))
        last = self._last_hit.get(host)
        if last is not None:
            remaining = delay - (time.monotonic() - last)
            if remaining > 0:
                time.sleep(remaining)
        self._last_hit[host] = time.monotonic()

    def get(self, url: str, retries: int = 3, **kwargs) -> requests.Response:
        parts = urlparse(url)
        rp = self._robots_for(parts.netloc, parts.scheme)
        if not rp.can_fetch(USER_AGENT, url):
            raise Blocked(url)
        for attempt in range(1, retries + 1):
            self._wait(parts.netloc, rp)
            try:
                r = self.session.get(url, timeout=self.timeout, **kwargs)
                if r.status_code in (429, 500, 502, 503, 504) and attempt < retries:
                    time.sleep(30 * attempt)
                    continue
                r.raise_for_status()
                if "charset" not in r.headers.get("Content-Type", "").lower():
                    # requests falls back to ISO-8859-1 for text/html without a charset, which garbles
                    # umlauts ("Gro�er Preis"); these sites are UTF-8.
                    try:
                        r.content.decode("utf-8")
                        r.encoding = "utf-8"
                    except UnicodeDecodeError:
                        r.encoding = r.apparent_encoding
                return r
            except requests.RequestException:
                if attempt == retries:
                    raise
                time.sleep(30 * attempt)
        raise RuntimeError("unreachable")
