"""Hugging Face Papers adds what arXiv leaves out: the organisation and the code."""

from __future__ import annotations

from ..models import Person, Section, Signal
from ..text import clean, to_date


def fetch(ctx) -> list[Signal]:
    rows = ctx.http.get("https://huggingface.co/api/daily_papers", params={"limit": 100}).json()
    return [s for s in parse(rows, ctx.settings) if s.published_at and s.published_at >= ctx.since("papers")]


def parse(rows: list[dict], settings) -> list[Signal]:
    out = []
    for row in rows:
        p = row["paper"]
        title = clean(p["title"])
        if not settings.topics_in(title) and "Robotics" not in settings.topics_in(clean(p.get("summary"), 500)):
            continue
        org = (p.get("organization") or {}).get("fullname") or (p.get("organization") or {}).get("name")
        repo = p.get("githubRepo")
        facts = {"code": bool(repo), "upvotes": p.get("upvotes") or 0}
        if org:
            facts["organisation"] = clean(org)
        if link := repo or p.get("projectPage"):
            facts["project"] = link
        names = [clean(a["name"]) for a in p.get("authors", [])]
        out.append(
            Signal(
                source="hf_papers",
                key=p["id"],
                section=Section.PAPERS,
                company=title,
                title=title,
                url=f"https://huggingface.co/papers/{p['id']}",
                published_at=to_date(p.get("publishedAt")),
                summary=clean(p.get("summary"), 280),
                ids={"arxiv": p["id"]},
                facts=facts,
                people=[Person(name=n) for n in names[:2]],
            )
        )
    return out
