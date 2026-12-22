from __future__ import annotations

import hashlib
import json
import re
import shutil
from datetime import date, datetime
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from .cards import MONTH, WEEK, since, top_papers
from .models import Card, Section
from .settings import ROOT, Settings
from .sources import LABELS, SOURCES
from .store import Store


def plain(c: Card) -> str:
    """One line about a team we only have a clue for."""
    if c.why:
        return c.summary
    seen = {e.source for e in c.evidence}
    if "huggingface" in seen:
        return "Put robot data or models online. We found no launch announcement."
    if "formd" in seen:
        return "Told the US regulator it raised private money. We found no launch announcement."
    return c.summary


# Rough rates, used only to say which round was biggest. No converted figure is ever shown.
TO_USD = {"$": 1, "₹": 1 / 85, "rs": 1 / 85, "€": 1.1, "£": 1.3}
SCALE = {"k": 1e3, "m": 1e6, "mn": 1e6, "million": 1e6, "b": 1e9, "bn": 1e9, "billion": 1e9, "cr": 1e7, "crore": 1e7, "lakh": 1e5}
AMOUNT = re.compile(r"^(\$|₹|rs\.?)?\s*(?:(€|£))?\s*([\d.,]+)\s*([a-z]+)?", re.IGNORECASE)


def usd(amount: str | None) -> int:
    """'Rs 48 Cr' -> about 5.6 million. 0 when the amount can't be read."""
    m = AMOUNT.match((amount or "").strip())
    if not m or not (m.group(1) or m.group(2)):
        return 0
    try:
        value = float(m.group(3).replace(",", ""))
    except ValueError:
        return 0
    rate = TO_USD[(m.group(2) or m.group(1)).lower().rstrip(".")]
    return round(value * SCALE.get((m.group(4) or "").lower(), 1) * rate)


def site(out: Path, store: Store, cards: list[Card], settings: Settings, now: datetime, repo_url: str) -> None:
    env = Environment(
        loader=FileSystemLoader(ROOT / "site"), autoescape=True, undefined=StrictUndefined, trim_blocks=True, lstrip_blocks=True
    )
    env.filters["longday"] = lambda d: f"{d:%A} {d.day} {d:%B}"
    env.filters["shortday"] = lambda d: f"{d.day} {d:%b}"
    env.filters["money"] = lambda a: re.sub(r"\s*(?:million|mn|m)\b", "M", a, flags=re.IGNORECASE) if a else "Undisclosed"
    env.filters["place"] = lambda c: {"United States": "US", "USA": "US"}.get(p := c.split(",")[0].strip(), p)
    env.filters["plain"] = plain
    env.filters["usd"] = usd
    env.filters["org"] = lambda c: next((r.removeprefix("From ") for r in c.reasons if r.startswith("From ")), "")
    # The version changes with the content, so a browser can never pair a new page with an old style file.
    assets = b"".join(p.read_bytes() for p in sorted((ROOT / "site/static").glob("*.[cj]s*")))
    env.globals["v"] = hashlib.sha256(assets).hexdigest()[:10]
    env.globals |= {"repo_url": repo_url, "now": now, "today": now.date(), "week_from": since(now.date(), WEEK)}
    out.mkdir(parents=True, exist_ok=True)
    shutil.copytree(ROOT / "site/static", out / "static", dirs_exist_ok=True)

    runs = store.runs()
    health = runs[-1]["sources"] if runs else []
    agent = store.read("agent_status.json", None)
    shown: list[Card] = []
    news = []  # one block per live domain; a company sits in the first that fits
    for s in (s for s in settings.sectors if s.live):
        # Every paper we read is a robotics paper, so papers sit with robotics.
        fits = [
            c for c in cards if c not in shown and (set(s.topics) & set(c.topics) or c.section is Section.PAPERS and s.slug == "robotics")
        ]
        shown += fits
        lists = {k.value: [c for c in fits if c.section is k] for k in Section}
        news.append((s, lists | {"papers_week": top_papers(fits, now.date(), WEEK), "papers_month": top_papers(fits, now.date(), MONTH)}))

    def write(name, template, **kw):
        return (out / name).write_text(env.get_template(template).render(**kw))

    write(
        "index.html",
        "index.html",
        sectors=settings.sectors,
        news=news,
        n_new=sum(c.new_today for c in shown),
        first_edition=len({r["started"][:10] for r in runs}) <= 1,
        failed=[LABELS[h["source"]] for h in health if not h["ok"]],
        agent=agent,
    )
    digests = sorted((json.loads(p.read_text()) for p in (store.root / "digests").glob("*.json")), key=lambda d: d["date"], reverse=True)
    for d in digests:
        d["cards"] = [Card.model_validate(c) for c in d["cards"]]
        d["day"] = date.fromisoformat(d["date"])
        d["file"] = f"digest-{d['kind']}-{d['date']}.html"
        write(d["file"], "digest.html", d=d)
    write("digests.html", "digests.html", digests=digests)
    rejected = (
        [json.loads(x) for x in (store.root / "rejected.jsonl").read_text().splitlines()][-20:]
        if (store.root / "rejected.jsonl").exists()
        else []
    )
    write(
        "method.html",
        "method.html",
        health=health,
        labels=LABELS,
        disabled=settings.disabled_sources,
        agent=agent,
        rejected=rejected[::-1],
        dismissed=store.read("dismissed.json", {}),
        score=store.read("scorecard.json", None),
        n_sources=len([s for s in SOURCES if s not in settings.disabled_sources]),
    )
    (out / "cards.json").write_text(json.dumps([c.model_dump(mode="json") for c in cards], ensure_ascii=False, indent=1))
    (out / ".nojekyll").write_text("")
