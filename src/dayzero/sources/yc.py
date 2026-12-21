"""Y Combinator's directory, through the free yc-oss mirror that refreshes daily."""

from __future__ import annotations

from ..models import Section, Signal
from ..text import clean, domain_of, to_date

BASE = "https://yc-oss.github.io/api"
SECTORS = ("Robotics", "Drones", "Aviation and Space", "Defense", "Energy", "Semiconductor", "Industrials", "Climate")


def fetch(ctx) -> list[Signal]:
    meta = ctx.http.get(f"{BASE}/meta.json").json()
    out = []
    for slug in recent_batches(ctx.today):
        if slug in meta["batches"]:
            out += parse(ctx.http.get(f"{BASE}/batches/{slug}.json").json(), ctx.settings)
    return [s for s in out if s.published_at and s.published_at >= ctx.since("launched")]


def recent_batches(today) -> list[str]:
    """The batches whose companies can still be appearing: this year's and next year's."""
    return [f"{season}-{year}" for year in (today.year, today.year + 1) for season in ("winter", "spring", "summer", "fall")]


def parse(companies: list[dict], settings) -> list[Signal]:
    out = []
    for c in companies:
        sector = c.get("subindustry") or ""
        about = " ".join([c.get("one_liner") or "", " ".join(c.get("tags") or [])])
        if not (any(x in sector for x in SECTORS) or settings.topics_in(about)):
            continue
        d = domain_of(c.get("website"))
        out.append(
            Signal(
                source="yc",
                key=c["slug"],
                section=Section.LAUNCHED,
                company=clean(c["name"]),
                title=f"{clean(c['name'])} joined YC's {c['batch']} batch",
                url=c["url"],
                published_at=to_date(c.get("launched_at")),
                summary=clean(c.get("one_liner"), 240),
                quote="",
                country=clean(c.get("all_locations")) or None,
                ids={"yc": c["slug"]} | ({"domain": d} if d else {}),
                facts={"yc_batch": c["batch"], "sector": sector, "detail": clean(c.get("long_description"), 300)},
            )
        )
    return out
