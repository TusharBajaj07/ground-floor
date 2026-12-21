from __future__ import annotations

import json
import shutil
from datetime import date, datetime
from itertools import groupby
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from .models import Card, Section
from .settings import ROOT, Settings
from .sources import LABELS, SOURCES
from .store import Store


def by_day(cards: list[Card]) -> list[tuple[date, list[Card]]]:
    return [(d, list(rows)) for d, rows in groupby(cards, key=lambda c: c.day)]


def site(out: Path, store: Store, cards: list[Card], settings: Settings, now: datetime, repo_url: str) -> None:
    env = Environment(
        loader=FileSystemLoader(ROOT / "site"), autoescape=True, undefined=StrictUndefined, trim_blocks=True, lstrip_blocks=True
    )
    env.filters["longday"] = lambda d: f"{d:%A} {d.day} {d:%B}"
    env.filters["shortday"] = lambda d: f"{d.day} {d:%b}"
    env.globals |= {"repo_url": repo_url, "now": now, "today": now.date()}
    out.mkdir(parents=True, exist_ok=True)
    shutil.copytree(ROOT / "site/static", out / "static", dirs_exist_ok=True)

    sections = {s.value: [c for c in cards if c.section is s] for s in Section}
    runs = store.runs()
    health = runs[-1]["sources"] if runs else []
    agent = store.read("agent_status.json", None)
    shown = [c for c in cards]

    def write(name, template, **kw):
        return (out / name).write_text(env.get_template(template).render(**kw))

    write(
        "index.html",
        "index.html",
        launched=by_day(sections["launched"]),
        about=by_day(sections["about_to_launch"]),
        papers=by_day(sections["papers"]),
        money=sections["money"],
        n_new=sum(c.new_today for c in shown),
        first_edition=len({r["started"][:10] for r in runs}) <= 1,
        topics=sorted({t for c in shown for t in c.topics}),
        any_india=any(c.india for c in shown),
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
