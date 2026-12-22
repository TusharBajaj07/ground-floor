from __future__ import annotations

import hashlib
import logging
from datetime import datetime
from pathlib import Path

from . import cards as cards_mod
from . import digest, earlier, enrich, findings, render
from .http import Http
from .models import Card, Section
from .settings import Settings
from .store import Store

log = logging.getLogger("dayzero")


def current_cards(store: Store, settings: Settings, now: datetime, http: Http) -> list[Card]:
    signals = store.signals()
    enrich.domain_ages(signals, store, settings, http)
    votes = store.read("cache.json", {}).get("hf_papers", {}).get("votes", {})
    dismissed = store.read("dismissed.json", {})
    cards = cards_mod.build(signals, settings, now.date(), dismissed, votes)
    if launches := earlier.find(cards, store, now, http):
        cards = cards_mod.build(signals + launches, settings, now.date(), dismissed, votes)
    return cards


def write_agent_input(store: Store, settings: Settings, now: datetime, http: Http) -> None:
    """Today's worksheet for Claude: what we have, and what still needs a human-readable line."""
    cards = current_cards(store, settings, now, http)
    # Of the papers, only the ones on the page: the week's and the month's most voted.
    shown = {c.id for days in cards_mod.TOP_PAPERS for c in cards_mod.top_papers(cards, now.date(), days)}
    cards = [c for c in cards if c.section is not Section.PAPERS or c.id in shown]
    store.write(
        "agent_input.json",
        {
            "date": str(now.date()),
            "candidates": {
                c.id: {
                    "company": c.company,
                    "section": c.section,
                    "day": str(c.day),
                    "summary": c.summary,
                    "quote": c.quote,
                    "x_post": c.x_post,
                    "links": [e.url for e in c.evidence],
                    "clue": c.clue,
                    "ids": c.ids,
                    "needs_writing": not c.why,
                    "votes": c.votes,
                }
                for c in cards
                if c.section is not Section.MONEY or c.id.removeprefix("round-") not in {x.id for x in cards}
            },
            "raised_recently": [c.company for c in cards if c.section is Section.MONEY],
        },
    )


def run(
    store: Store,
    settings: Settings,
    now: datetime,
    out: Path,
    repo_url: str,
    page_url: str,
    findings_file: Path | None = None,
    http: Http | None = None,
) -> dict[str, str]:
    http = http or Http(settings.user_agent)
    if findings_file and findings_file.exists():
        take_findings(store, settings, now, findings_file.read_text(errors="replace"), http)
    cards = [c for c in current_cards(store, settings, now, http) if not c.lead_only]
    store.write("cards.json", [c.model_dump(mode="json") for c in cards])
    messages = {}
    first = len({r["started"][:10] for r in store.runs()}) <= 1
    if text := digest.save(store, "daily", now.date(), digest.daily(cards, now.date(), first), page_url):
        messages["daily"] = text
    if now.weekday() == 0 and (
        text := digest.save(
            store, "weekly", now.date(), digest.weekly(cards, now.date()), page_url, store.read("note.json", {}).get("text")
        )
    ):
        messages["weekly"] = text
    render.site(out, store, cards, settings, now, repo_url)
    log.info("published %d cards", len(cards))
    return messages


def take_findings(store: Store, settings: Settings, now: datetime, raw: str, http: Http) -> None:
    digest_id = hashlib.sha256(raw.encode()).hexdigest()
    if store.read("agent_status.json", {}).get("file") == digest_id:
        return  # already handled; publishing again must not change anything
    candidates = store.read("agent_input.json", {}).get("candidates", {})
    accepted, dismissed, rejected = findings.check(raw, settings, http, now, candidates)
    store.add_signals(accepted)
    if dismissed:
        store.write("dismissed.json", store.read("dismissed.json", {}) | dismissed)
    store.append("rejected.jsonl", rejected)
    try:
        note = findings.Findings.model_validate_json(raw).note
    except ValueError:
        note = None
    if note:
        store.write("note.json", {"date": str(now.date()), "text": findings.clean(note, 900)})
    store.write(
        "agent_status.json",
        {"file": digest_id, "date": str(now.date()), "accepted": len(accepted), "rejected": len(rejected), "dismissed": len(dismissed)},
    )
    log.info("agent: %d accepted, %d rejected, %d dismissed", len(accepted), len(rejected), len(dismissed))
