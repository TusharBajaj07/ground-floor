"""Robotics start-ups in Hacker News's monthly "Who is hiring?" thread.

A team often hires before it announces itself. Only posts that say they are early
(stealth, pre-seed, founding engineer) are kept, and Claude checks each one.
"""

from __future__ import annotations

import re
from datetime import timedelta

from ..models import Section, Signal
from ..text import clean, domain_of, to_date

SEARCH = "https://hn.algolia.com/api/v1/search_by_date"
EARLY = re.compile(
    r"stealth|pre-?seed|\bseed\b|founding (?:\w+ ){0,3}(?:engineer|team|designer)|first (?:\w+ )?(?:engineer|hire)|early[- ]stage",
    re.IGNORECASE,
)
LATE = re.compile(r"\bseries[- ][a-z]\b|publicly traded|\b(?:[2-9]\d\d|\d,\d{3})\+? (?:employees|people)", re.IGNORECASE)
LINK = re.compile(r"https?://[^\s|)<>\"']+")


def fetch(ctx) -> list[Signal]:
    start = ctx.since("about_to_launch")
    threads = ctx.http.get(SEARCH, params={"tags": "story,author_whoishiring", "query": "who is hiring", "hitsPerPage": 6}).json()["hits"]
    out: dict[str, Signal] = {}
    for t in threads:
        # A thread opens on the 1st and fills over the month.
        if "who is hiring" not in t["title"].lower() or to_date(t["created_at"]) < start - timedelta(days=31):
            continue
        data = ctx.http.get(SEARCH, params={"tags": f"comment,story_{t['objectID']}", "hitsPerPage": 1000}).json()
        for s in parse(data, int(t["objectID"]), ctx.settings):
            if s.published_at >= start:
                out.setdefault(s.key, s)
    return list(out.values())


def parse(data: dict, thread: int, settings) -> list[Signal]:
    out = []
    for hit in data["hits"]:
        if hit.get("parent_id") != thread:
            continue
        raw = re.sub(r'<a href="([^"]+)"[^>]*>.*?</a>', r" \1 ", hit.get("comment_text") or "")
        text = clean(raw)
        head = text.split("|")
        name = clean(re.sub(r"\(.*?\)|https?://\S+", " ", head[0]))
        terms = settings.topics["Robotics"] + settings.topics["Drones"]
        mentions = len(re.findall("|".join(rf"\b{re.escape(t.rstrip('*'))}" for t in terms), text, re.IGNORECASE))
        if len(head) < 3 or not name or len(name) > 40 or mentions < 2 or not EARLY.search(text) or LATE.search(text):
            continue
        domain = next((d for u in LINK.findall(text) if (d := domain_of(u))), None)
        out.append(
            Signal(
                source="hiring",
                key=hit["objectID"],
                section=Section.ABOUT,
                company=name,
                title=f"{name} is hiring early staff",
                url=f"https://news.ycombinator.com/item?id={hit['objectID']}",
                published_at=to_date(hit["created_at"]),
                summary=pitch(text, name),
                ids={"domain": domain} if domain else {},
                facts={"hiring": True},
            )
        )
    return out


def pitch(text: str, name: str) -> str:
    """The sentence where they say what they do."""
    m = re.search(rf"((?:We(?:'re| are)? (?:build|mak|develop)|{re.escape(name)} (?:is|builds|makes))[^.!?]{{15,220}}[.!?])", text)
    return clean(m.group(1), 240) if m else ""
