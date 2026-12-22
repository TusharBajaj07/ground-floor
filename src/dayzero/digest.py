"""Daily note and weekly digest. Written once, then never changed."""

from __future__ import annotations

import re
from datetime import date, timedelta

from .cards import WEEK, top_papers
from .models import Card, Section
from .store import Store

TITLES = {Section.LAUNCHED: "Just launched", Section.ABOUT: "Early signals", Section.MONEY: "Raised", Section.PAPERS: "Papers"}
WEEKLY_CAPS = {Section.LAUNCHED: 10, Section.ABOUT: 8, Section.MONEY: 8, Section.PAPERS: 5}


def daily(cards: list[Card], today: date, first_edition: bool) -> list[Card]:
    """What is new since yesterday. The first edition has no yesterday, so it takes the past week."""
    if first_edition:
        caps, out = {Section.LAUNCHED: 7, Section.MONEY: 4, Section.ABOUT: 4}, []
        for section, cap in caps.items():
            out += [c for c in cards if c.section is section and c.day and c.day >= today - timedelta(days=7)][:cap]
        return out
    return [c for c in cards if c.new_today][:15]


def weekly(cards: list[Card], today: date) -> list[Card]:
    out = []
    for section, cap in WEEKLY_CAPS.items():
        if section is Section.PAPERS:
            out += top_papers(cards, today, WEEK)[:cap]
            continue
        week = [c for c in cards if c.section is section and c.day and c.day > today - timedelta(days=7)]
        out += sorted(week, key=lambda c: (-bool(c.why), -len(c.proof), -(c.day.toordinal())))[:cap]
    return out


def save(store: Store, kind: str, today: date, cards: list[Card], page_url: str, note: str | None = None) -> str | None:
    """Returns the markdown to send, or None when it was already published or there is nothing to say."""
    name = f"digests/{kind}-{today}.json"
    if not cards or (store.root / name).exists():
        return None
    store.write(name, {"kind": kind, "date": str(today), "note": note, "cards": [c.model_dump(mode="json") for c in cards]})
    return markdown(cards, page_url, note)


def markdown(cards: list[Card], page_url: str, note: str | None = None) -> str:
    out = []
    if note:
        out += ["**What this week means** (written by Claude)", "", safe(note), ""]
    for section, title in TITLES.items():
        rows = [c for c in cards if c.section is section]
        if not rows:
            continue
        out += [f"### {title}", ""]
        for c in rows:
            link = c.x_post or (c.evidence[0].url if c.evidence else page_url)
            line = f"- **[{safe(c.company)}]({link})**, {c.day:%-d %b}"
            if c.round and section is Section.MONEY:
                line += ": " + ", ".join(
                    filter(
                        None, [c.round.amount, c.round.round_type, f"led by {safe(c.round.lead)}" if c.round.lead else "lead not stated"]
                    )
                )
            else:
                line += f". {safe(c.summary or c.quote)}"
            if c.why:
                line += f" *{safe(c.why)}*"
            out.append(line)
        out.append("")
    return "\n".join(out + [f"[Open Ground Floor]({page_url})"])


def safe(text: str) -> str:
    """Quoted text must not ping GitHub users, close issues or inject formatting."""
    text = re.sub(r"([\\`*_\[\]<>|])", r"\\\1", text)
    return re.sub(r"([@#])(?=\w)", "\\1\u200b", text)
