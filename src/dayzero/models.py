"""Records passed between the collector, the Claude agent and the publisher."""

from __future__ import annotations

import hashlib
from datetime import date, datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class Section(StrEnum):
    LAUNCHED = "launched"
    ABOUT = "about_to_launch"
    PAPERS = "papers"
    MONEY = "money"


class Round(BaseModel):
    company: str
    amount: str | None = None
    round_type: str | None = None
    lead: str | None = None


class Person(BaseModel):
    name: str
    role: str | None = None
    url: str | None = None


class Signal(BaseModel):
    """One observation from one source. Never edited once stored."""

    model_config = ConfigDict(extra="forbid")

    source: str
    key: str  # stable identifier within the source
    section: Section
    company: str
    title: str
    url: str
    published_at: date | None = None
    first_seen_at: datetime | None = None
    baseline: bool = False  # found on this source's first run, so "new to us" means nothing
    summary: str = ""
    why: str = ""  # why it matters; only Claude writes this
    quote: str = ""  # the founder's own words, when we have them
    x_post: str | None = None
    country: str | None = None
    ids: dict[str, str] = Field(default_factory=dict)  # strong identifiers: x_status, domain, hf...
    facts: dict[str, str | int | float | bool] = Field(default_factory=dict)
    people: list[Person] = Field(default_factory=list)
    round: Round | None = None

    @property
    def id(self) -> str:
        return hashlib.sha1(f"{self.source}|{self.key}".encode()).hexdigest()[:16]


class Evidence(BaseModel):
    source: str
    url: str
    label: str
    checked: bool = True


class Card(BaseModel):
    """What the reader sees."""

    id: str
    section: Section
    company: str
    headline: str
    summary: str = ""
    why: str = ""
    quote: str = ""
    x_post: str | None = None
    day: date | None = None
    lead_only: bool = False  # an early signal Claude has not checked yet: on the worksheet, never on the page
    first_seen: date | None = None
    new_today: bool = False
    clue: str = ""
    reasons: list[str] = Field(default_factory=list)
    proof: list[str] = Field(default_factory=list)
    topics: list[str] = Field(default_factory=list)
    india: bool = False
    country: str | None = None
    match: str = "confirmed"  # or "inferred"
    people: list[Person] = Field(default_factory=list)
    round: Round | None = None
    tracked_investor: str | None = None
    votes: int | None = None  # papers: readers' votes on Hugging Face's daily list
    evidence: list[Evidence] = Field(default_factory=list)
    ids: dict[str, str] = Field(default_factory=dict)


class SourceHealth(BaseModel):
    source: str
    ok: bool
    fetched: int = 0
    new: int = 0
    error: str | None = None
    seconds: float = 0
    last_ok: date | None = None
