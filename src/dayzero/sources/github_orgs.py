"""New GitHub organisations about robots, kept only when a young company stands behind them.

Most new organisations are clubs, labs and hobby projects. A company has its own
website, the website names it, and the address was not registered years ago. Even then
this is only a lead: the page waits until Claude has checked it (see `publish`).
"""

from __future__ import annotations

import logging
import os
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date

import httpx

from ..models import Section, Signal
from ..text import clean, domain_of, norm_name, to_date
from .huggingface import ACADEMIC, FOREIGN

log = logging.getLogger("dayzero")
API = "https://api.github.com/graphql"
QUERY = """query($q: String!, $after: String) { search(query: $q, type: USER, first: 100, after: $after) {
  pageInfo { hasNextPage endCursor } nodes { ... on Organization {
  login name description websiteUrl location createdAt repositories { totalCount } } } } }"""
MAX_PAGES = 5
MAX_WEBSITE_DAYS = 730
MAX_REPOS = 40  # beyond this it is an archive or a long-running shop
NOT_COMPANY = re.compile(
    r"\blab\b|hobb|\bdiy\b|youtube|directory|\bindex\b|\bguide\b|newsletter|newsroom|\btracker\b|compare \d|tutorial|\bgames?\b"
    r"|\be\. ?v\.|\bfrc\b|\bftc\b|first (?:tech|robotics)|hackathon|trading|therapy|research (?:group|initiative|code)|surgeon"
    r"|collective|special interest|free,? (?:and )?open|for schools|marketplace|\bsourcing\b|non-?profit|foundation\b|\bcourses?\b",
    re.IGNORECASE,
)


def fetch(ctx) -> list[Signal]:
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if not token:
        raise RuntimeError("GitHub search needs GH_TOKEN")
    found: dict[str, dict] = {}
    for word in ctx.settings.github_queries:
        q = f"{word} type:org created:>={ctx.since('about_to_launch')} repos:>0"
        after = None
        for _ in range(MAX_PAGES):
            body = {"query": QUERY, "variables": {"q": q, "after": after}}
            reply = ctx.http.post(API, body, {"Authorization": f"Bearer {token}"}).json()
            if not reply.get("data"):
                raise RuntimeError(f"GitHub search: {str(reply)[:120]}")
            page = reply["data"]["search"]
            found |= {o["login"]: o for o in page["nodes"] if o}
            after = page["pageInfo"]["endCursor"]
            if not page["pageInfo"]["hasNextPage"]:
                break
    leads = [o for o in found.values() if looks_like_company(o)]
    seen = ctx.cache.setdefault("websites", {})
    todo, checked = [o for o in leads if o["login"] not in seen], {}
    with ThreadPoolExecutor(max_workers=6) as pool:
        for o, result in zip(todo, pool.map(lambda o: website(ctx.http, o), todo), strict=True):
            checked[o["login"]] = result
    seen |= {k: v for k, v in checked.items() if v and not v.get("retry")}
    return [s for o in leads if (s := build(o, (seen | checked).get(o["login"]) or {}, ctx.today))]


def name_of(o: dict) -> str:
    """'GUMA Robots - toolkit' and 'Fayama: IA pour…' keep only the name."""
    return re.split(r"\s+[-–—|·]\s+|:\s", clean(o.get("name") or o["login"]))[0]


def looks_like_company(o: dict) -> bool:
    text = clean(o.get("description"))
    if not text or FOREIGN.search(text) or o["repositories"]["totalCount"] > MAX_REPOS:
        return False
    domain = domain_of(o.get("websiteUrl"))
    if not domain or re.search(r"(?:^|\.)(?:edu|ac|gov)(?:\.|$)", domain):
        return False
    return not (NOT_COMPANY.search(f"{name_of(o)} {text}") or ACADEMIC.search(f"{name_of(o)} {text}"))


def website(http, o: dict) -> dict | None:
    """Does the site name the company, and when was its address registered? None means ask again another day."""
    domain = domain_of(o["websiteUrl"])
    try:
        text = clean(http.get_untrusted(f"https://{domain}/")[1])
    except httpx.HTTPStatusError:
        return {"named": False}
    except Exception as e:  # down, or not https
        log.info("website of %s: %s", o["login"], type(e).__name__)
        return None
    flat = re.sub(r"[^\w]+", "", text.casefold())
    first = norm_name(name_of(o).split()[0])  # "VECTIN Robotics" often signs itself "VECTIN"
    named = norm_name(name_of(o)) in flat or norm_name(o["login"]) in flat or (len(first) >= 5 and first in flat)
    if not named:
        return {"named": False}
    registered = None
    try:
        base = ".".join(domain.split(".")[-2:])
        events = http.get(f"https://rdap.org/domain/{base}", retries=1).json().get("events", [])
        registered = next((e["eventDate"][:10] for e in events if e.get("eventAction") == "registration"), None)
    except (httpx.HTTPError, ValueError) as e:
        if not (isinstance(e, httpx.HTTPStatusError) and e.response.status_code in (400, 404)):
            log.info("registration date for %s: %s", domain, type(e).__name__)
            return {"named": True, "retry": True}  # busy: Claude can judge it today, and we ask again tomorrow
    return {"named": named, "registered": registered}


def build(o: dict, site: dict, today: date) -> Signal | None:
    registered = to_date(site.get("registered"))
    # Some registries (.io, .de) publish no date. Those go to Claude to judge.
    if not site.get("named") or (registered and (today - registered).days > MAX_WEBSITE_DAYS):
        return None
    name = name_of(o)
    return Signal(
        source="github",
        key=o["login"].lower(),
        section=Section.ABOUT,
        company=name,
        title=f"{name} opened a GitHub account",
        url=f"https://github.com/{o['login']}",
        published_at=to_date(o["createdAt"]),
        summary=clean(o["description"], 200),
        country=clean(o.get("location"), 60) or None,
        ids={"github": o["login"].lower(), "domain": domain_of(o["websiteUrl"])},
        facts={"github_opened": o["createdAt"][:10], "link": f"https://{domain_of(o['websiteUrl'])}"}
        | ({"domain_registered": str(registered)} if registered else {}),
    )
