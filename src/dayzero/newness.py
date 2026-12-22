"""Is this a new company, or an established one with an update?

A strong clue is enough; weak ones are needed in pairs. The limits are starting guesses, tuned with the scorecard.
"""

from __future__ import annotations

import re
from datetime import date

from .match import Group
from .settings import Settings
from .sources.huggingface import ACADEMIC

INTRO = re.compile(
    r"\b(?:out of stealth|introducing|we'?re launching|today,? we(?:'re| are)? (?:launch|introduc|announc|unveil)\w*"
    r"|meet \w+|proud to announce|excited to (?:announce|introduce|share)|we(?:'re| are) building|founded|first product)",
    re.IGNORECASE,
)
LATE_STAGE = re.compile(r"series [b-h]|public", re.IGNORECASE)
EARLY_STAGE = re.compile(r"pre-?seed|^seed", re.IGNORECASE)
FOLLOWER_LIMIT = 60_000
WEAK = {"small", "intro"}


def rejected(g: Group, settings: Settings, dismissed: dict[str, str]) -> str | None:
    from .text import norm_name

    for s in g.signals:
        if settings.is_established(s.company):
            return "established company"
        if reason := dismissed.get(norm_name(s.company)):
            return reason
        if LATE_STAGE.search(str(s.facts.get("stage", ""))):
            return f"already at {s.facts['stage']}"
        if int(s.facts.get("followers", 0)) > FOLLOWER_LIMIT:
            return "large existing following"
        if int(s.facts.get("launches_on_record", 0)) > 2:
            return "several launches already"
        if re.search(r"universit|institute of tech", s.company, re.IGNORECASE):
            return "a university, not a company"
        if s.source == "huggingface" and ACADEMIC.search(s.company):
            return "a class or research project"
    return None


def clues(g: Group, today: date) -> dict[str, str]:
    found: dict[str, str] = {}
    for s in g.signals:
        f = s.facts
        if (when := f.get("domain_registered")) and (today - date.fromisoformat(str(when))).days <= 730:
            found["domain"] = f"website registered {date.fromisoformat(str(when)):%b %Y}"
        if when := f.get("account_created"):
            found["account"] = f"Hugging Face account opened {date.fromisoformat(str(when)):%b %Y}"
        if when := f.get("github_opened"):
            found["github"] = f"GitHub account opened {date.fromisoformat(str(when)):%b %Y}"
        if f.get("hiring"):
            found["hiring"] = "says it is early in its hiring post"
        if (batch := f.get("yc_batch")) and recent_batch(str(batch), today):
            found["yc"] = f"in YC's {batch} batch"
        if EARLY_STAGE.search(str(f.get("stage", ""))):
            found["stage"] = f"{str(f['stage']).lower()} stage"
        if 0 < int(f.get("followers", 0)) < 10_000:
            found["small"] = f"small account ({int(f['followers']):,} followers)"
        if s.source == "hackernews" or INTRO.search(f"{s.quote} {s.title if s.source == 'agent' else ''}"):
            found["intro"] = "introduces itself in its post"
        if f.get("left_stealth"):
            found["stealth"] = "just out of stealth"
        if f.get("filing"):
            found["filing"] = "filed a first notice of a private fundraise"
    return found


def recent_batch(batch: str, today: date) -> bool:
    m = re.search(r"(\d{4}|\d\d)$", batch)
    return bool(m) and int(m.group(1)) % 100 >= today.year % 100


def is_new(g: Group, today: date) -> bool:
    if any(s.source in ("yc", "formd", "huggingface", "github", "hiring", "agent", "owner") for s in g.signals):
        return True  # these sources only yield young companies, or a person already judged it
    named = [s for s in g.signals if s.source != "hackernews" or s.facts.get("named")]
    if not named:
        return False
    if all(s.source == "hackernews" for s in g.signals):  # needs a real, recent website, not just a repo
        return "domain" in clues(g, today)
    return sum(1 if c in WEAK else 2 for c in clues(g, today)) >= 2
