"""Decide which signals are about the same company.

confirmed: they share a strong identifier (website, X post, account, arXiv id).
inferred:  same name plus one supporting fact. The page says "probably the same".
A name alone never joins two signals.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .models import Section, Signal
from .settings import Settings
from .text import norm_name

# A founder's personal account can post for several companies, so x_handle is only a supporting fact.
STRONG = ("domain", "x_status", "hf", "github", "yc", "cik", "arxiv", "card")
MAX_GAP_DAYS = 90


@dataclass
class Group:
    signals: list[Signal] = field(default_factory=list)
    inferred: str | None = None  # the supporting fact, when any join was inferred


def group(signals: list[Signal], settings: Settings) -> list[Group]:
    parent = list(range(len(signals)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    seen: dict[tuple[str, str], int] = {}
    for i, s in enumerate(signals):
        for kind in STRONG:
            if value := s.ids.get(kind):
                j = seen.setdefault((kind, value.lower()), i)
                parent[find(i)] = find(j)

    by_name: dict[str, list[int]] = {}
    for i, s in enumerate(signals):
        if s.section is not Section.PAPERS and len(norm_name(s.company)) >= 3:
            by_name.setdefault(norm_name(s.company), []).append(i)
    inferred: dict[int, str] = {}
    for members in by_name.values():
        for a, i in enumerate(members):
            for j in members[a + 1 :]:
                if find(i) != find(j) and (fact := supporting_fact(signals[i], signals[j], settings)):
                    parent[find(j)] = find(i)
                    inferred[i] = fact

    groups: dict[int, Group] = {}
    for i, s in enumerate(signals):
        groups.setdefault(find(i), Group()).signals.append(s)
    for i, fact in inferred.items():
        groups[find(i)].inferred = fact
    return list(groups.values())


def supporting_fact(a: Signal, b: Signal, settings: Settings) -> str | None:
    if a.ids.get("x_handle") and a.ids.get("x_handle") == b.ids.get("x_handle"):
        return "same X account"
    if any(str(x.facts.get("card", "")).removeprefix("round-") == norm_name(y.company) for x, y in ((a, b), (b, a))):
        return "same name, checked by Claude"
    if a.published_at and b.published_at and abs((a.published_at - b.published_at).days) > MAX_GAP_DAYS:
        return None
    if a.round and b.round and a.round.lead and a.round.lead == b.round.lead:
        return "same lead investor"
    shared = set(topics(a, settings)) & set(topics(b, settings))
    return f"same name, both in {sorted(shared)[0].lower()}" if shared else None


def topics(s: Signal, settings: Settings) -> list[str]:
    # The directory's "chips" list includes cloud software, so there the launch's own words must say it.
    sector = "" if s.facts.get("sector") == "chips" else str(s.facts.get("sector", ""))
    text = " ".join([s.company, s.title, s.summary, s.quote, sector, str(s.facts.get("category", ""))])
    return settings.topics_in(text)
