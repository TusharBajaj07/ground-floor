"""Hacker News 'Show HN' posts, through its public search API."""

from __future__ import annotations

import re
from datetime import UTC, datetime, time

from ..models import Section, Signal
from ..text import clean, domain_of, github_owner, to_date

URL = "https://hn.algolia.com/api/v1/search_by_date"

# On topic, but not a company making the thing.
NOT_COMPANY = re.compile(r"\b(?:games?|puzzle|quiz|book|course|newsletter|blog|podcast|zodiac)\b", re.IGNORECASE)


def fetch(ctx) -> list[Signal]:
    start = int(datetime.combine(ctx.since("launched"), time(), UTC).timestamp())
    found: dict[str, Signal] = {}
    for q in ctx.settings.hn_queries:
        data = ctx.http.get(
            URL, params={"tags": "show_hn", "query": q, "hitsPerPage": 100, "numericFilters": f"created_at_i>{start}"}
        ).json()
        for s in parse(data, ctx.settings):
            found[s.key] = s
    return list(found.values())


def parse(data: dict, settings) -> list[Signal]:
    out = []
    for hit in data["hits"]:
        title = re.sub(r"^Show HN:\s*", "", clean(hit.get("title")))
        # The search matches loosely ("robotic writing"), so the title itself must be on topic.
        if not title or not settings.topics_in(title) or NOT_COMPANY.search(title):
            continue
        parts = re.split(r"\s+[–—-]\s+|:\s+|,\s+", title, maxsplit=1)
        name, pitch = parts[0], parts[1] if len(parts) > 1 else ""
        url = hit.get("url") or f"https://news.ycombinator.com/item?id={hit['objectID']}"
        ids = {}
        if d := domain_of(url):
            ids["domain"] = d
        if g := github_owner(url):
            ids["github"] = g
        out.append(
            Signal(
                source="hackernews",
                key=hit["objectID"],
                section=Section.LAUNCHED,
                company=name,
                title=title,
                url=f"https://news.ycombinator.com/item?id={hit['objectID']}",
                published_at=to_date(hit["created_at"]),
                summary=pitch,
                quote=clean(hit.get("story_text"), 300),
                ids=ids,
                facts={
                    "points": hit.get("points") or 0,
                    "code": bool(g),
                    "link": url,
                    # A bare sentence with no product name is usually a hobby project.
                    "named": bool(pitch) and len(name.split()) <= 4,
                },
            )
        )
    return out
