"""How many known launches can our sources find, without searching by name?"""

from __future__ import annotations

import statistics
from datetime import date, datetime

import yaml

from .http import Http
from .models import Section
from .settings import ROOT, Settings
from .sources import LABELS, doomers, huggingface, launchvideo
from .store import Store
from .text import norm_name, to_date


def same(a: str, b: str) -> bool:
    a, b = norm_name(a), norm_name(b)
    return a == b or (min(len(a), len(b)) >= 4 and (a.startswith(b) or b.startswith(a)))


def run(store: Store, settings: Settings, now: datetime, http: Http) -> dict:
    known = yaml.safe_load((ROOT / "scorecard/launches.yaml").read_text())
    pool: list[tuple[str, str, date]] = []  # (source, company, day)
    for sector in doomers.SECTORS:
        pool += [
            ("doomers", s.company, s.published_at)
            for s in doomers.parse_list(http.get(f"https://doomers.ai/launches/{sector}.md").text, sector)
        ]
    for month in sorted({k["announced"].strftime("%B %Y") for k in known}):
        for q in settings.launch_queries:  # the same words the daily run uses, for that month
            pool += [
                ("launchvideo", s.company, s.published_at)
                for s in launchvideo.parse(http.get(launchvideo.URL, params={"q": f"{q} {month}"}).text)
            ]
    pool += [
        (s.source, s.company, s.published_at) for s in store.signals() if s.section is not Section.PAPERS and s.source not in ("owner",)
    ]
    rows = []
    for k in known:
        hits = {src for src, name, day in pool if same(name, k["company"]) and day and abs((day - k["announced"]).days) <= 21}
        # We heard about some of these on Bluesky, so finding them there proves nothing.
        hits -= {src for src in hits if LABELS[src].lower() in k["learned_from"].lower()}
        rows.append(
            {
                "company": k["company"],
                "announced": str(k["announced"]),
                "learned_from": k["learned_from"],
                "where": sorted(LABELS[h] for h in hits),
                "earlier": earlier(k, http),
            }
        )
    result = {"checked": str(now.date()), "launches": rows, "found": sum(bool(r["where"]) for r in rows), "live": live(store)}
    store.write("scorecard.json", result)
    return result


def earlier(k: dict, http: Http) -> str | None:
    """Looked up by name, so this shows a clue existed. It isn't counted as a find."""
    if not k.get("hf"):
        return None
    rows = http.get(f"{huggingface.API}/datasets", params={"author": k["hf"]}).json()
    days = [d for r in rows if (d := to_date(r.get("createdAt"))) and d < k["announced"]]
    return (
        f"Hugging Face dataset dated {min(days):%-d %b}, {(k['announced'] - min(days)).days} days before (may have been private then)"
        if days
        else None
    )


def live(store: Store) -> dict:
    """Days from launch to first sight, for launches that appeared after our first run."""
    lags = [
        (s.first_seen_at.date() - s.published_at).days
        for s in store.signals()
        if s.section is Section.LAUNCHED
        and not s.baseline
        and s.published_at
        and s.first_seen_at
        and s.source not in ("owner",)
        and s.first_seen_at.date() > first_day(store)
    ]
    return {"count": len(lags), "median_days": statistics.median(lags) if lags else None}


def first_day(store: Store) -> date:
    runs = store.runs()
    return date.fromisoformat(runs[0]["started"][:10]) if runs else date.max
