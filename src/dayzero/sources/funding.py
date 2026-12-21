"""Funding rounds from news feeds whose terms allow it. Anything not stated stays empty."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET

from ..models import Round, Section, Signal
from ..text import clean, to_date

AMOUNT = re.compile(r"(?:US\$|\$|€|£|₹|Rs\.?\s?|INR\s?)\s?\d[\d.,]*\s*(?:billion|million|crore|lakh|bn|mn|cr|[MBK])?\b", re.IGNORECASE)
VERB = r"(?:raises?|raised|secures?|bags?|nets?|lands?|closes?|gets|picks up|launches with|emerges? .*? with)"
ROUND = re.compile(r"\b(pre-?seed|seed|pre-series [a-h]|series [a-h]\d?\+?|bridge|maiden|angel)\b", re.IGNORECASE)
_WORD = r"[A-Z0-9][\w&'’-]*(?:\.\w+)*"
_NAME = rf"{_WORD}(?: (?:{_WORD}|of|&))*"
# "Prime Minute, a startup run by veterans" names the company when the headline does not.
_IN_BODY = re.compile(rf"\b({_WORD}(?: {_WORD}){{0,3}}), an? [\w -]*?(?:startup|company|firm|maker)\b")
LEAD = re.compile(rf"(?:co-)?led by (?:existing investors? )?({_NAME}(?:(?:, | and ){_NAME})?)")
LEAD_BEFORE = re.compile(rf"({_NAME}) (?:co-)?led the")
SKIP = re.compile(
    r"\b(IPO|this week|weekly|funding and acquisitions|stake|acquires?|in talks|revenue|loss|profit|startups raise|fund (?:i|ii|iii|iv)\b|maiden fund\b)",
    re.IGNORECASE,
)
_PREFIX = re.compile(
    r"^(?:exclusive:?|\[?update\]?:?|[\w-]+(?:tech)? (?:startup|firm|company|brand|platform|maker)s?|.*?-(?:backed|based|led)(?: [a-z][\w-]*)*)\s+",
    re.IGNORECASE,
)


def fetch_entrackr(ctx) -> list[Signal]:
    return keep(parse(ctx.http.get("https://entrackr.com/rss").text, "entrackr", india=True), ctx)


def fetch_techcrunch(ctx) -> list[Signal]:
    out = {}
    for section in ("venture", "robotics", "startups"):
        xml = ctx.http.get(f"https://techcrunch.com/category/{section}/feed/").text
        out |= {s.key: s for s in keep(parse(xml, "techcrunch"), ctx)}
    return list(out.values())


def keep(signals: list[Signal], ctx) -> list[Signal]:
    """Rounds in our topics only. A food brand's raise is not our business."""
    return [
        s for s in signals if s.published_at and s.published_at >= ctx.since("money") and ctx.settings.topics_in(f"{s.title} {s.summary}")
    ]


def parse(xml: str, source: str, india: bool = False) -> list[Signal]:
    out = []
    for item in ET.fromstring(xml).iter("item"):
        title, link = clean(item.findtext("title")), clean(item.findtext("link"))
        # Feeds put the article in <description> or <content:encoded>. We store a short extract only.
        body = clean(max((c.text or "" for c in item if c.tag not in ("link", "guid")), key=len))
        r = parse_round(title, body)
        if not r or not link:
            continue
        out.append(
            Signal(
                source=source,
                key=link,
                section=Section.MONEY,
                company=r.company,
                title=title,
                url=link,
                published_at=to_date(item.findtext("pubDate")),
                summary=clean(body, 200),
                round=r,
                country="India" if india else None,
            )
        )
    return out


def parse_round(title: str, body: str = "") -> Round | None:
    m = re.search(rf"^(.+?)\s+{VERB}\b", title, re.IGNORECASE)
    if not m or SKIP.search(title):
        return None
    amount = AMOUNT.search(title)
    if not amount:
        return None
    text = f"{title}. {body}"
    kind = ROUND.search(title) or ROUND.search(body[:500])
    lead = LEAD.search(text) or LEAD_BEFORE.search(text)
    return Round(
        company=company_from(m.group(1), body),
        amount=clean(amount.group(0)),
        round_type=kind.group(1) if kind else None,
        lead=lead.group(1).strip(" .") if lead else None,
    )


def company_from(subject: str, body: str = "") -> str:
    """'Deeptech startup Aktoria Robotics' -> 'Aktoria Robotics'"""
    subject = subject.split(",")[0]
    if m := re.search(r"\b(?:startup|firm|company|brand|platform|maker)\s+([A-Z0-9].*)$", subject):
        return m.group(1).strip()
    stripped = _PREFIX.sub("", subject)
    if any(w[:1].islower() for w in stripped.split()) and (m := _IN_BODY.search(body)):
        return m.group(1)
    return (stripped if stripped[:1].isupper() or stripped[:1].isdigit() else subject).strip()
