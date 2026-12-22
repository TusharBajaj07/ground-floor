"""Check what the Claude agent hands in before any of it reaches the page.

The agent reads the open web, and a page can contain text written to steer it.
So its file is treated like any stranger's input: strict shape, short plain text,
and every item needs a link we can open that names the company.
"""

from __future__ import annotations

import json
import logging
import re
from datetime import date, datetime, timedelta
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .http import Http
from .models import Person, Round, Section, Signal
from .settings import Settings
from .text import clean, domain_of, norm_name, x_date, x_status, x_url

log = logging.getLogger("dayzero")
MAX_FILE_BYTES = 200_000
Url = Annotated[str, Field(pattern=r"^https://[^\s<>\"']{4,500}$")]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Who(Strict):
    name: str = Field(max_length=80)
    role: str | None = Field(None, max_length=80)
    url: Url | None = None


class Raised(Strict):
    amount: str = Field(pattern=r"^(?:\$|₹ ?|Rs\.? ?|€|£)[\d.,]+ ?(?:K|M|B|crore|lakh)?$")
    round_type: str | None = Field(None, max_length=30)
    lead: str | None = Field(None, max_length=80)


class Item(Strict):
    company: str = Field(min_length=2, max_length=200)  # paper titles are long
    section: Literal["launched", "about_to_launch", "papers", "money"]
    card: str | None = Field(None, max_length=120)  # set when completing a card we already had
    what: str = Field(min_length=10, max_length=280)
    why: str = Field(min_length=10, max_length=280)
    published_at: date
    website: Url | None = None
    x_post: Url | None = None
    country: str | None = Field(None, max_length=60)
    raised: Raised | None = None
    people: list[Who] = Field(default_factory=list, max_length=4)
    evidence: list[Url] = Field(min_length=1, max_length=5)


class Dismissed(Strict):
    company: str = Field(max_length=80)
    reason: str = Field(max_length=140)


class Findings(Strict):
    date: date
    note: str | None = Field(None, max_length=900)  # weekly "what this week means"
    searches: list[Annotated[str, Field(max_length=200)]] = Field(default_factory=list, max_length=80)
    items: list[dict] = Field(default_factory=list, max_length=100)
    dismissed: list[Dismissed] = Field(default_factory=list, max_length=120)


def check(
    raw: str, settings: Settings, http: Http, now: datetime, candidates: dict[str, dict]
) -> tuple[list[Signal], dict[str, str], list[dict]]:
    """Returns (accepted signals, dismissed companies, rejected items with reasons)."""
    today = now.date()
    if len(raw.encode()) > MAX_FILE_BYTES:
        return [], {}, [{"company": "(whole file)", "reason": "file too large", "date": str(today)}]
    try:
        f = Findings.model_validate(json.loads(raw))
    except (ValidationError, ValueError) as e:
        return [], {}, [{"company": "(whole file)", "reason": f"wrong shape: {str(e)[:200]}", "date": str(today)}]
    accepted, rejected = [], []
    for row in f.items:
        name = clean(str(row.get("company", "?")), 80)
        try:
            accepted.append(accept(Item.model_validate(row), settings, http, now, candidates))
        except ValidationError as e:
            err = e.errors()[0]
            rejected.append({"company": name, "reason": f"{'.'.join(map(str, err['loc']))}: {err['msg']}"[:200], "date": str(today)})
        except ValueError as e:
            rejected.append({"company": name, "reason": str(e)[:200], "date": str(today)})
    dismissed = {norm_name(d.company): clean(d.reason, 140) for d in f.dismissed if norm_name(d.company)}
    return accepted, dismissed, rejected


def accept(item: Item, settings: Settings, http: Http, now: datetime, candidates: dict[str, dict]) -> Signal:
    today = now.date()
    section = Section(item.section)
    # An X post carries its own date, which beats whatever was typed.
    day = x_date(item.x_post) or item.published_at
    if day > today + timedelta(days=1):
        raise ValueError("date is in the future")
    if day < today - timedelta(days=settings.windows_days[item.section]):
        raise ValueError("too old for this section")
    if settings.is_established(item.company):
        raise ValueError("established company")
    # The card may have changed since Claude read the worksheet. The evidence still has to stand on its own.
    known = candidates.get(item.card or "")
    links = list(dict.fromkeys(([x_url(item.x_post)] if x_url(item.x_post) else []) + item.evidence))
    results = {u: verify(u, item.company, http) for u in links}
    good = [u for u, r in results.items() if r.ok]
    unchecked = [u for u, r in results.items() if r.unchecked]
    if not good and not unchecked:
        raise ValueError("no link could be opened that names the company: " + "; ".join(r.note for r in results.values())[:140])
    seen_text = " ".join(r.text for r in results.values()).casefold()
    # Only name people who appear on a page we opened ourselves.
    people = [
        Person(name=clean(p.name, 80), role=clean(p.role, 80) or None, url=p.url)
        for p in item.people
        if clean(p.name).casefold() in seen_text
    ]
    raised = None
    if item.raised:  # only a figure and an investor that a page we opened also gives
        figure = re.sub(r"[^\d.]", "", item.raised.amount).strip(".")
        if re.search(rf"(?<![\d.]){re.escape(figure)}(?![\d]|\.\d)", seen_text):
            lead = clean(item.raised.lead, 80)
            raised = Round(
                company=clean(item.company, 200),
                amount=item.raised.amount,
                round_type=clean(item.raised.round_type, 30) or None,
                lead=lead if lead and all(n in seen_text for n in re.split(r", | and ", lead.casefold())) else None,
            )
    if section is Section.MONEY and not raised:
        raise ValueError("no page we opened gives that amount")
    ids = dict(known["ids"]) if known else {}
    post = x_url(item.x_post) if x_url(item.x_post) in good else None
    if post:
        handle, status = x_status(post)
        ids |= {"x_status": status, "x_handle": handle.lower()}
    if item.website and (d := domain_of(item.website)) and verify(item.website, item.company, http).ok:
        ids["domain"] = d
    main = (good or unchecked)[0]
    return Signal(
        source="agent",
        key=f"{norm_name(item.company)}:{item.section}:{today}",
        section=section,
        company=clean(item.company, 200),
        title=clean(item.what, 120),
        url=main,
        published_at=day,
        first_seen_at=now,
        summary=clean(item.what, 280),
        why=clean(item.why, 280),
        x_post=post,
        country=clean(item.country, 60) or None,
        ids=ids,
        people=people,
        round=raised,
        facts={
            "unchecked": not good,
        }
        | ({"card": item.card} if known else {})
        | ({"label": "LinkedIn"} if "linkedin.com" in main else {}),
    )


class Result(BaseModel):
    ok: bool = False
    unchecked: bool = False
    text: str = ""
    note: str = ""


def verify(url: str, company: str, http: Http) -> Result:
    """Open the link and look for the company's name on it."""
    host = domain_of(url) or url.split("/")[2]
    try:
        if x_status(url):
            data = http.get(
                "https://publish.twitter.com/oembed", params={"url": x_url(url), "omit_script": "1", "dnt": "true"}, retries=1
            ).json()
            text = f"{data.get('author_name', '')} {data.get('author_url', '').rsplit('/', 1)[-1]} {clean(data.get('html'))}"
        elif re.search(r"(^|\.)linkedin\.com$", host):
            return Result(unchecked=True, note="LinkedIn pages are not opened")
        else:
            text = clean(http.get_untrusted(url)[1])
    except Exception as e:  # a dead or hostile link is simply not evidence
        return Result(note=f"{host}: {type(e).__name__}")
    flat = re.sub(r"[^\w]+", "", text.casefold())
    # "Vectin Robotics" may sign itself "Vectin", but only on vectin.org
    short = norm_name(company.split()[0])
    own_site = len(short) >= 5 and short == host.removeprefix("www.").split(".")[0]
    if norm_name(company) in flat or (own_site and short in flat):
        return Result(ok=True, text=text[:200_000])
    return Result(note=f"{host}: company not named")
