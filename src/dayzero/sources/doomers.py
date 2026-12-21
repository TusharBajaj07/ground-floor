"""doomers.ai: every launch on X it measures, listed by sector and date.

Reads the plain-text copies the site publishes for AI readers. One small sector
page per run, plus a page for each launch we have not seen before.
"""

from __future__ import annotations

import re
from collections import Counter

from ..models import Round, Section, Signal
from ..text import clean, compact_number, norm_name, to_date, x_status, x_url

SECTORS = ("robotics", "chips")
ROW = re.compile(r"\[([^\]]+?): ([\d.,]+[KMB]?) views on X, (\d{4}-\d\d-\d\d)\]\((https://doomers\.ai/launches/([\w.-]+))\)")


def fetch(ctx) -> list[Signal]:
    signals: dict[str, Signal] = {}
    for sector in SECTORS:
        for s in parse_list(ctx.http.get(f"https://doomers.ai/launches/{sector}.md").text, sector):
            signals.setdefault(s.key, s)
    recent = sorted((s for s in signals.values() if s.published_at >= ctx.since("launched")), key=lambda s: s.published_at, reverse=True)
    fresh = [s for s in recent if s.id not in ctx.known][: ctx.settings.limits.detail_pages_per_run]
    for s in fresh:
        add_detail(s, ctx.http.get(s.url + ".md").text)
    return fresh


def parse_list(markdown: str, sector: str) -> list[Signal]:
    rows = ROW.findall(markdown)
    launches = Counter(norm_name(r[0]) for r in rows)
    return [
        Signal(
            source="doomers",
            key=slug,
            section=Section.LAUNCHED,
            company=clean(name),
            title=f"{clean(name)} launched on X",
            url=url,
            published_at=to_date(day),
            facts={"views": compact_number(views) or 0, "sector": sector, "launches_on_record": launches[norm_name(name)]},
        )
        for name, views, day, url, slug in rows
    ]


def add_detail(s: Signal, markdown: str) -> None:
    post = re.search(r"\[Open on X[^\]]*\]\((\S+?)\)", markdown)
    if post and (status := x_status(post.group(1))):
        s.x_post = x_url(post.group(1))
        s.ids |= {"x_handle": status[0].lower(), "x_status": status[1]}
        words = markdown[post.end() :].strip().split("\n\n")[0]
        if not re.match(r"[\d.,KMB]+ likes", words):
            s.quote = clean(words, 400)
    if m := re.search(r"from ([\d,]+) followers", markdown):
        s.facts["followers"] = int(m.group(1).replace(",", ""))
    if m := re.search(r"\(YC ([A-Z]\d\d)\)", markdown):
        s.facts["yc_batch"] = m.group(1)
    if m := re.search(r"announced an? (\$[\d.]+[KMB]?) ([\w-]+(?: [A-H])?) round", markdown):
        s.facts["stage"] = m.group(2)
        lead = re.search(r"led by (@\w+|[A-Z][\w&.]*(?: [A-Z][\w&.]*){0,3})", s.quote)
        s.round = Round(
            company=s.company, amount=m.group(1), round_type=m.group(2), lead=lead.group(1).lstrip("@").rstrip(".") if lead else None
        )
    if re.search(r"carries an? [\d:]+ (?:video|second)", markdown):
        s.facts["video"] = True
