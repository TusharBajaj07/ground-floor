from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict

from .text import has_term, norm_name

ROOT = Path(__file__).resolve().parents[2]


class Limits(BaseModel):
    detail_pages_per_run: int = 25
    about_to_launch: int = 18
    domain_lookups_per_run: int = 40
    org_lookups_per_run: int = 80


class Sector(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    topics: list[str]
    live: bool = False

    @property
    def slug(self) -> str:
        return self.name.lower().replace(" ", "-")


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_agent: str
    topics: dict[str, list[str]]
    sectors: list[Sector]
    launch_queries: list[str]
    hn_queries: list[str]
    stealth_queries: list[str]
    formd_queries: list[str]
    github_queries: list[str] = []
    arxiv_query: str
    tracked_investors: list[str] = []
    india_markers: list[str] = []
    windows_days: dict[str, int]
    limits: Limits = Limits()
    disabled_sources: dict[str, str] = {}
    established: list[str] = []
    established_groups: list[str] = []

    def topics_in(self, text: str) -> list[str]:
        return [name for name, terms in self.topics.items() if has_term(text, terms)]

    def is_india(self, text: str) -> bool:
        return has_term(text, self.india_markers) is not None

    def is_established(self, company: str) -> bool:
        name = norm_name(company)
        first = norm_name(company.split()[0]) if company.split() else ""
        return name in {norm_name(e) for e in self.established} or first in self.established_groups


def load(path: Path | None = None) -> Settings:
    return Settings.model_validate(yaml.safe_load((path or ROOT / "config/settings.yaml").read_text()))
