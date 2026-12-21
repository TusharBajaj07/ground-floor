"""Posts on Bluesky saying that a company has just come out of stealth.

Mostly written by newsletters and reporters, often within a day. The company's
name is taken only from a sentence that says it left stealth; otherwise we skip.
"""

from __future__ import annotations

import re

from ..models import Section, Signal
from ..text import clean, domain_of, to_date

URL = "https://api.bsky.app/xrpc/app.bsky.feed.searchPosts"
_NAME = r"(?:[A-Z][\w&'’-]*(?:\.[\w]+)?)(?: (?:[A-Z0-9][\w&'’-]*)){0,3}"
_LEAVES = r"(?:is|has|just|has just|came|comes|coming|has come|emerges?|emerged|has emerged|exits?|exited|leaves|left|launches|launched|has launched|debuts?)"
SAYS = re.compile(rf"(?:^|[.!?:] |\bNEW: |\bstartup )({_NAME})(?:, [^.!?]{{3,70}},)? {_LEAVES}\b[^.!?]{{0,40}}\bstealth\b")
# Looking back at an earlier launch, not reporting a new one.
OLD = re.compile(
    r"\b(?:months?|weeks?|years?) (?:out of|after)\b|stealth (?:in|on|back in) (?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)|in talks",
    re.I,
)
NOT_NAMES = {"Startup", "The", "This", "It", "Another", "Former", "Today", "New", "Company", "They", "We"}


def fetch(ctx) -> list[Signal]:
    found: dict[str, Signal] = {}
    for word in ctx.settings.stealth_queries:
        data = ctx.http.get(URL, params={"q": f'"stealth" {word}', "sort": "latest", "limit": "50"}).json()
        for s in parse(data, ctx.settings):
            if s.published_at >= ctx.since("launched"):
                found.setdefault(s.company.casefold(), s)
    return list(found.values())


def describe(raw: str, company: str) -> str:
    """The paragraph naming the company, plus the next if it carries on. Feed bots append adverts."""
    parts = [p for p in (clean(re.sub(r"https?://\S+|#\w+", "", p)) for p in raw.splitlines()) if p]
    at = next((i for i, p in enumerate(parts) if company in p), 0)
    keep = parts[at : at + 1]
    if re.match(r"(?:its?|the (?:company|startup|team)|they|their)\b", " ".join(parts[at + 1 : at + 2]), re.IGNORECASE):
        keep += parts[at + 1 : at + 2]
    return clean(re.sub(r"\s*Source:?$", "", " ".join(keep)), 240)


def parse(data: dict, settings) -> list[Signal]:
    out = []
    for post in data["posts"]:
        record = post["record"]
        if record.get("langs") and "en" not in record["langs"]:
            continue
        text = clean(record["text"])
        m = SAYS.search(text)
        if not m or OLD.search(text) or m.group(1).split()[0] in NOT_NAMES or not settings.topics_in(text):
            continue
        company, handle = m.group(1), post["author"]["handle"]
        link = ((record.get("embed") or {}).get("external") or {}).get("uri")
        facts = {"left_stealth": True, "label": f"Bluesky post by {handle}"}
        if link and link.startswith("https://") and domain_of(link):
            facts["link"] = link
        out.append(
            Signal(
                source="bluesky",
                key=f"{handle}:{company}",
                section=Section.LAUNCHED,
                company=company,
                title=f"{company} came out of stealth",
                url=f"https://bsky.app/profile/{handle}/post/{post['uri'].rsplit('/', 1)[-1]}",
                published_at=to_date(record["createdAt"]),
                summary=describe(record["text"], company),
                facts=facts,
            )
        )
    return out
