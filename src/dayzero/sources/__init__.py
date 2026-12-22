"""Each source is a module-level function: fetch(ctx) -> list[Signal].

To add one, write the function and list it in SOURCES.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, timedelta

from ..http import Http
from ..models import Signal
from ..settings import Settings


@dataclass
class Context:
    http: Http
    settings: Settings
    today: date
    known: set[str] = field(default_factory=set)  # signal ids already stored
    cache: dict = field(default_factory=dict)  # kept between runs

    def since(self, section: str) -> date:
        return self.today - timedelta(days=self.settings.windows_days[section])


from . import arxiv, bluesky, doomers, formd, funding, github_orgs, hackernews, hf_papers, hiring, huggingface, launchvideo, yc  # noqa: E402

SOURCES: dict[str, Callable[[Context], list[Signal]]] = {
    "launchvideo": launchvideo.fetch,
    "doomers": doomers.fetch,
    "hackernews": hackernews.fetch,
    "bluesky": bluesky.fetch,
    "yc": yc.fetch,
    "huggingface": huggingface.fetch,
    "formd": formd.fetch,
    "github": github_orgs.fetch,
    "hiring": hiring.fetch,
    "arxiv": arxiv.fetch,
    "hf_papers": hf_papers.fetch,
    "entrackr": funding.fetch_entrackr,
    "techcrunch": funding.fetch_techcrunch,
}

LABELS = {
    "launchvideo": "launchvideo.com",
    "doomers": "doomers.ai",
    "hackernews": "Hacker News",
    "bluesky": "Bluesky",
    "yc": "Y Combinator directory",
    "huggingface": "Hugging Face",
    "formd": "US Form D filing",
    "github": "GitHub",
    "hiring": "Hacker News hiring thread",
    "arxiv": "arXiv",
    "hf_papers": "Hugging Face Papers",
    "entrackr": "Entrackr",
    "techcrunch": "TechCrunch",
    "agent": "Claude web search",
    "owner": "Link from the editor",
}
