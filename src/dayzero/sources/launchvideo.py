"""launchvideo.com: a directory of launch videos posted on X.

Uses the search address the site publishes for AI agents, as it asks agents to do.
"""

from __future__ import annotations

import re

from ..models import Section, Signal
from ..text import clean, compact_number, to_date, x_status, x_url

URL = "https://www.launchvideo.com/.well-known/search"


def fetch(ctx) -> list[Signal]:
    month = ctx.today.strftime("%B %Y")
    found: dict[str, Signal] = {}
    for query in ctx.settings.launch_queries:
        text = ctx.http.get(URL, params={"q": f"{query} {month}"}).text
        for s in parse(text):
            if s.published_at and s.published_at >= ctx.since("launched") and relevant(s, ctx.settings):
                found[s.key] = s
    return list(found.values())


def relevant(s: Signal, settings) -> bool:
    if "robotics" in str(s.facts.get("category", "")).lower():
        return True
    return bool(settings.topics_in(f"{s.company} {s.title} {s.summary}"))


def parse(markdown: str) -> list[Signal]:
    out = []
    for block in re.split(r"^## ", markdown, flags=re.MULTILINE)[1:]:
        heading = re.sub(r"\s*\(score:.*?\)\s*$", "", block.splitlines()[0]).strip()
        page = re.search(r"^https://www\.launchvideo\.com/directory/(\S+)$", block, re.MULTILINE)
        fields = dict(re.findall(r"^- ([A-Za-z ]+): (.*)$", block, re.MULTILINE))
        post = x_status(fields.get("Launch post"))
        if not page or not post or page.group(1).startswith("company/"):
            continue
        body = re.search(r'^(.+?) launched (?:with|(.+?),) "(.*?)",? on X on', block, re.MULTILINE)
        company, product, pitch = (body.group(1), body.group(2), body.group(3)) if body else (heading, None, "")
        company = re.sub(r"\s+(Pre-Seed|Seed|Series [A-H])$", "", company, flags=re.IGNORECASE)
        tags = [t.strip() for t in fields.get("Tags", "").split(",")]
        stage = next((t for t in tags if re.fullmatch(r"Pre-?seed|Seed|Series [A-H]\+?|Public", t, re.IGNORECASE)), None)
        facts = {
            "category": fields.get("Category", ""),
            "views": compact_number(fields.get("Views", "")) or 0,
            "funding_post": "Funding announcement" in tags,
            "video": True,
        }
        if stage:
            facts["stage"] = stage
        out.append(
            Signal(
                source="launchvideo",
                key=page.group(1),
                section=Section.LAUNCHED,
                company=clean(company),
                title=clean(f"{company} launched {product}" if product else f"{company} launched"),
                url=page.group(0),
                published_at=to_date(fields.get("Launch date")),
                summary=clean(pitch, 240),
                x_post=x_url(fields.get("Launch post")),
                country="India" if "India" in tags else None,
                ids={"x_status": post[1], "x_handle": post[0].lower()},
                facts=facts,
            )
        )
    return out
