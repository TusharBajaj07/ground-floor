"""Did an 'early signal' company already launch? Ask the launch directories by name.

The daily readers only keep the last 30 days, so a launch from before that is
invisible to them. Anything found here is stored as an ordinary launch signal,
and `cards.build` never lists a company with a known launch as an early signal.
"""

from __future__ import annotations

import logging
import re
import unicodedata
from datetime import datetime

import httpx

from .http import Http
from .models import Card, Section, Signal
from .sources import doomers, launchvideo
from .store import Store
from .text import company_words, norm_name, to_date

log = logging.getLogger("dayzero")
CHECKS = "launch_checks.json"  # company -> the day both directories last answered


def on_launchvideo(company: str, http: Http) -> Signal | None:
    text = http.get(launchvideo.URL, params={"q": company}, retries=0).text
    hits = [s for s in launchvideo.parse(text) if norm_name(s.company) == norm_name(company) and s.published_at]
    return min(hits, key=lambda s: s.published_at, default=None)


def on_doomers(company: str, http: Http) -> Signal | None:
    plain = unicodedata.normalize("NFKD", company_words(company)).encode("ascii", "ignore").decode()  # Aulë -> Aule
    slug = re.sub(r"[^a-z0-9]+", "-", plain.lower()).strip("-")
    if not slug:
        return None
    url = f"https://doomers.ai/launches/{slug}"
    try:
        text = http.get(url + ".md", retries=0).text
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 404:
            return None
        raise
    posted = re.search(r"^Posted (\d{4}-\d\d-\d\d) by @", text, re.MULTILINE)
    if not posted:
        return None
    s = Signal(
        source="doomers",
        key=slug,
        section=Section.LAUNCHED,
        company=company,
        title=f"{company} launched on X",
        url=url,
        published_at=to_date(posted.group(1)),
    )
    doomers.add_detail(s, text)
    return s


DIRECTORIES = (on_launchvideo, on_doomers)


def find(cards: list[Card], store: Store, now: datetime, http: Http) -> list[Signal]:
    """Launches of today's early-signal companies that we had not stored. Asks once a day per company."""
    checked: dict[str, str] = store.read(CHECKS, {})
    todo = [c for c in cards if c.section is Section.ABOUT and checked.get(norm_name(c.company)) != str(now.date())]
    found: list[Signal] = []
    answered = {norm_name(c.company) for c in todo}
    for look in DIRECTORIES:
        for c in todo:
            try:
                if s := look(c.company, http):
                    s.first_seen_at = now
                    found.append(s)
            except Exception as e:  # a directory being down must not stop the page; ask again next run
                log.warning("launch check stopped at %s: %s: %s", c.company, type(e).__name__, e)
                answered = set()
                break
    if answered:
        store.write(CHECKS, checked | dict.fromkeys(answered, str(now.date())))
    return store.add_signals(found)
