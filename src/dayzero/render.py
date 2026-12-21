from __future__ import annotations

import hashlib
import json
import re
import shutil
from datetime import date, datetime
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined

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
        return "Put robot data or models online, but hasn't announced itself."
    if "formd" in seen:
        return "Told the US regulator it raised private money, but hasn't announced itself."
    return c.summary


def site(out: Path, store: Store, cards: list[Card], settings: Settings, now: datetime, repo_url: str) -> None:
    env = Environment(
        loader=FileSystemLoader(ROOT / "site"), autoescape=True, undefined=StrictUndefined, trim_blocks=True, lstrip_blocks=True
    )
    env.filters["longday"] = lambda d: f"{d:%A} {d.day} {d:%B}"
    env.filters["shortday"] = lambda d: f"{d.day} {d:%b}"
    env.filters["money"] = lambda a: re.sub(r"\s*(?:million|mn|m)\b", "M", a, flags=re.IGNORECASE) if a else "Undisclosed"
    env.filters["place"] = lambda c: {"United States": "US", "USA": "US"}.get(p := c.split(",")[0].strip(), p)
    env.filters["plain"] = plain
    # The version changes with the content, so a browser can never pair a new page with an old style file.
    assets = b"".join(p.read_bytes() for p in sorted((ROOT / "site/static").glob("*.[cj]s*")))
    env.globals["v"] = hashlib.sha256(assets).hexdigest()[:10]
    env.globals |= {"repo_url": repo_url, "now": now, "today": now.date()}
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
        news.append((s, {k.value: [c for c in fits if c.section is k] for k in Section}))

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
