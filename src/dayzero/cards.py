"""Turn stored signals into the cards a reader sees, in order, with reasons."""

from __future__ import annotations

import re
from datetime import date, timedelta
from urllib.parse import urlsplit

from .match import STRONG, Group, group, topics
from .models import Card, Evidence, Person, Section, Signal
from .newness import clues, is_new, rejected
from .settings import Settings
from .sources import LABELS
from .text import clean, norm_name

# Sources that read the same thing are one witness, not two.
WITNESS = {"launchvideo": "x", "doomers": "x", "arxiv": "paper", "hf_papers": "paper", "entrackr": "press", "techcrunch": "press"}
NEW_WITHIN_DAYS = 10  # something we only just noticed isn't "new" if it launched weeks ago
# Proof the card shows anyway, as a button or as its clue.
SHOWN_ALREADY = (["launch post or video"], ["public dataset or model"], ["fundraise filing"])
CLUE = {
    "launchvideo": "Launch video on X",
    "doomers": "Launch post on X",
    "hackernews": "Show HN post",
    "bluesky": "Reported leaving stealth",
    "yc": "Added to YC's directory",
    "huggingface": "Shared robotics data on Hugging Face",
    "formd": "US fundraise filing",
    "github": "New GitHub account",
    "hiring": "Hiring early staff",
    "arxiv": "Paper with code or project page",
    "hf_papers": "Paper with code or project page",
    "entrackr": "Funding news",
    "techcrunch": "Funding news",
    "agent": "Found by Claude's web search",
    "owner": "Spotted by the editor",
}
# Which source's wording to prefer.
VOICE = [
    "agent",
    "owner",
    "yc",
    "launchvideo",
    "hackernews",
    "bluesky",
    "huggingface",
    "hiring",
    "github",
    "doomers",
    "entrackr",
    "techcrunch",
    "formd",
    "hf_papers",
    "arxiv",
]


def build(
    signals: list[Signal], settings: Settings, today: date, dismissed: dict[str, str] | None = None, votes: dict[str, int] | None = None
) -> list[Card]:
    dismissed, votes = dismissed or {}, votes or {}
    windows = {Section(k): today - timedelta(days=v) for k, v in settings.windows_days.items()}
    live = [s for s in signals if s.published_at and windows[s.section] <= s.published_at <= today + timedelta(days=1)]
    # Launches of any age: one from two months ago still means the company isn't an early signal.
    launched = {norm_name(s.company) for s in signals if s.section is Section.LAUNCHED}
    cards: list[Card] = []
    for g in group(live, settings):
        sections = {s.section for s in g.signals}
        if sections == {Section.PAPERS}:
            paper = make(g, Section.PAPERS, settings, today)
            if (v := votes.get(paper.ids.get("arxiv", ""))) is not None:
                paper.votes = v  # newer than the count stored with the signal
            cards.append(paper)
            continue
        if Section.MONEY in sections or any(s.round for s in g.signals):
            cards.append(money(g, settings, today))
        news = [s for s in g.signals if s.section in (Section.LAUNCHED, Section.ABOUT)]
        if news and not rejected(g, settings, dismissed) and is_new(g, today):
            chosen = any(s.source in ("agent", "owner") for s in news)
            if not chosen and not any(topics(s, settings) for s in news):
                continue
            section = Section.LAUNCHED if Section.LAUNCHED in sections else Section.ABOUT
            if section is Section.ABOUT and launched & {norm_name(s.company) for s in news}:
                continue
            card = make(g, section, settings, today)
            card.lead_only = section is Section.ABOUT and not card.why
            cards.append(card)
    cards = [c for c in cards if c]
    out = []
    for section in Section:
        rows = sorted((c for c in cards if c.section is section), key=order)
        if section is Section.ABOUT:
            top = sorted(rows, key=lambda c: (-len(c.proof) - bool(c.why) * 3 - bool(c.summary), order(c)))
            keep = {c.id for c in top[: settings.limits.about_to_launch]}
            rows = [c for c in rows if c.id in keep]
        out += rows
    return out


def order(c: Card) -> tuple:
    """Newest day first, then more proof, then closer to our topics."""
    return (-(c.day or date.min).toordinal(), -len(c.proof), -len(c.topics), c.company.lower())


WEEK, MONTH = 7, 30
TOP_PAPERS = {WEEK: 8, MONTH: 10}


def since(today: date, days: int) -> date:
    """First day of the last `days` days, today included."""
    return today - timedelta(days=days - 1)


def top_papers(cards: list[Card], today: date, days: int) -> list[Card]:
    """Most-voted papers of the period. Readers' votes are the ranking; papers nobody voted on aren't ranked."""
    rows = [c for c in cards if c.section is Section.PAPERS and c.votes and c.day and c.day >= since(today, days)]
    return sorted(rows, key=lambda c: (-c.votes, -c.day.toordinal(), c.company))[: TOP_PAPERS[days]]


def pick(signals: list[Signal], attr: str):
    return next((v for s in signals if (v := getattr(s, attr))), None)


def pick_id(signals: list[Signal], kind: str) -> str:
    return next((s.ids[kind] for s in signals if s.ids.get(kind)), signals[0].id)


def make(g: Group, section: Section, settings: Settings, today: date) -> Card:
    # Preferred source first, and within a source the latest word.
    newest = sorted(g.signals, key=lambda s: str(s.first_seen_at or ""), reverse=True)
    ranked = sorted(newest, key=lambda s: VOICE.index(s.source) if s.source in VOICE else 99)
    own = [s for s in ranked if s.section is section] or ranked
    lead = own[0]
    text = " ".join(f"{s.company} {s.title} {s.summary} {s.quote} {s.country or ''}" for s in ranked)
    proof = proof_points(g)
    first_seen = min((s.first_seen_at.date() for s in ranked if s.first_seen_at), default=None)
    fresh = [s for s in ranked if s.first_seen_at and s.first_seen_at.date() == today and not s.baseline]
    subject = section is Section.PAPERS
    company = (
        clean(next((s.company for s in ranked if s.source != "formd"), lead.company))
        if not subject
        else next((s for s in ranked if s.source != "agent"), lead).title
    )
    quote = finish(pick(ranked, "quote") or "")
    summary = pick(own, "summary") or pick(ranked, "summary") or ""
    if ranked[0].source == "agent":
        summary = ranked[0].summary
    day = max(s.published_at for s in own) if subject else min(s.published_at for s in own)
    return Card(
        id=("paper-" + pick_id(ranked, "arxiv")) if subject else norm_name(company) or lead.id,
        section=section,
        company=company,
        headline=lead.title,
        summary=summary,
        why=pick(ranked, "why") or "",
        quote="" if quote[:60] == summary[:60] else quote,
        x_post=pick(ranked, "x_post"),
        day=day,
        first_seen=first_seen,
        new_today=len(fresh) == len(ranked) and day >= today - timedelta(days=NEW_WITHIN_DAYS),
        clue=CLUE.get(own[-1].source if own[0].source == "agent" else own[0].source, "Public post"),
        reasons=reasons(g, section, proof, today),
        proof=proof,
        topics=sorted({t for s in ranked for t in topics(s, settings)}),
        india=settings.is_india(text),
        votes=max((int(s.facts["upvotes"]) for s in ranked if "upvotes" in s.facts), default=None) if subject else None,
        country=pick(ranked, "country"),
        match="inferred" if g.inferred else "confirmed",
        people=people(ranked),
        round=pick(ranked, "round"),
        evidence=evidence(ranked),
        ids={k: v for s in reversed(ranked) for k, v in s.ids.items() if k in STRONG},
    )


def money(g: Group, settings: Settings, today: date) -> Card | None:
    rounds = sorted((s for s in g.signals if s.round), key=lambda s: (s.round.lead is None, s.section is not Section.MONEY))
    if not rounds:
        return None
    c = make(Group([s for s in g.signals if s.round], g.inferred), Section.MONEY, settings, today)
    best = rounds[0].round.model_copy()
    for s in rounds:  # one report may name the lead, another the round type
        best.amount, best.round_type, best.lead = (
            best.amount or s.round.amount,
            best.round_type or s.round.round_type,
            best.lead or s.round.lead,
        )
    text = " ".join(f"{s.title} {s.summary} {s.quote}" for s in g.signals)
    tracked = ", ".join(t for t in settings.tracked_investors if re.search(rf"\b{re.escape(t)}\b", text, re.IGNORECASE)) or None
    return c.model_copy(
        update={
            "id": "round-" + c.id,
            "round": best,
            "tracked_investor": tracked,
            "headline": rounds[0].title,
            "company": best.company,
            "topics": sorted({t for s in g.signals for t in topics(s, settings)}),
        }
    )


def proof_points(g: Group) -> list[str]:
    found: dict[str, str] = {}
    for s in g.signals:
        f = s.facts
        if f.get("video") or s.x_post:
            found["demo"] = "launch post or video"
        if f.get("code"):
            found["code"] = "public code"
        if f.get("demo_data"):
            found["data"] = "public dataset or model"
        if s.section is Section.PAPERS:
            found["paper"] = "paper"
        if f.get("filing"):
            found["money"] = "fundraise filing"
        if s.round:
            found["money"] = f"raised {s.round.amount}" if s.round.amount else "funding round"
    if len({WITNESS.get(s.source, s.source) for s in g.signals}) > 1:
        found["second"] = "seen in two independent places"
    return list(found.values())


def reasons(g: Group, section: Section, proof: list[str], today: date) -> list[str]:
    out = []
    if section in (Section.LAUNCHED, Section.ABOUT) and (c := clues(g, today)):
        out.append("Looks new: " + ", ".join(list(c.values())[:3]))
    if section is Section.PAPERS:
        for s in g.signals:
            if org := s.facts.get("organisation"):
                out.append(f"From {org}")
        out = list(dict.fromkeys(out))
    if proof and proof not in SHOWN_ALREADY:
        out.append("Evidence: " + ", ".join(proof))
    if g.inferred:
        out.append(f"Sources are probably about the same company ({g.inferred})")
    return out


def finish(quote: str) -> str:
    """Directories cut posts short. Show that, rather than implying the founder stopped there."""
    if not quote or re.search(r"[.!?…:)\"”’]$", quote) or not re.search(r"\w$", quote) or len(quote) < 200:
        return quote
    return quote + "…"


def people(signals: list[Signal]) -> list[Person]:
    seen: dict[str, Person] = {}
    for s in signals:
        for p in s.people:
            seen.setdefault(p.name.casefold(), p)
    return list(seen.values())[:4]


def site_name(url: str) -> str:
    host = (urlsplit(url).hostname or "").removeprefix("www.")
    return "X post" if host in ("x.com", "twitter.com") else host


def evidence(signals: list[Signal]) -> list[Evidence]:
    out: dict[str, Evidence] = {}
    for s in signals:
        out.setdefault(
            s.url,
            Evidence(
                source=s.source,
                url=s.url,
                label=str(s.facts.get("label") or (site_name(s.url) if s.source == "agent" else None) or LABELS.get(s.source, s.source)),
                checked=not s.facts.get("unchecked", False),
            ),
        )
        if (link := s.facts.get("project") or s.facts.get("link")) and str(link).startswith("https://"):
            out.setdefault(
                str(link),
                Evidence(
                    source=s.source,
                    url=str(link),
                    label="Code or project page" if s.facts.get("project") else "Linked page" if s.source == "bluesky" else "Website",
                ),
            )
    return list(out.values())[:6]
