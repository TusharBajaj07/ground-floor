"""Small text helpers shared by every source."""

from __future__ import annotations

import html
import re
from datetime import UTC, date, datetime
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit

_SUFFIX = re.compile(r"\b(inc|llc|ltd|limited|pvt|private|corp|corporation|co|gmbh|ag|sa|bv|plc)\b\.?", re.IGNORECASE)
_ROUND_WORDS = re.compile(r"\s+(pre-?seed|seed|series [a-h]\+?|funding|launch|raise)$", re.IGNORECASE)
_X_STATUS = re.compile(r"https?://(?:www\.|mobile\.)?(?:x|twitter)\.com/(\w{1,20})/status/(\d{5,25}?)(?=\D|$)", re.IGNORECASE)
# Hosts that are shared by many companies, so they never identify one.
SHARED_HOSTS = {
    "github.com",
    "github.io",
    "huggingface.co",
    "x.com",
    "twitter.com",
    "linkedin.com",
    "youtube.com",
    "youtu.be",
    "medium.com",
    "substack.com",
    "arxiv.org",
    "ycombinator.com",
    "news.ycombinator.com",
    "apps.apple.com",
    "play.google.com",
    "google.com",
    "notion.site",
    "vercel.app",
    "netlify.app",
    "techcrunch.com",
    "entrackr.com",
    "t.co",
    "launchvideo.com",
    "doomers.ai",
    "sec.gov",
    "producthunt.com",
    "ashbyhq.com",
    "greenhouse.io",
    "lever.co",
    "workable.com",
    "tally.so",
    "forms.gle",
    "pages.dev",
}


def clean(text: str | None, limit: int | None = None) -> str:
    text = html.unescape(re.sub(r"<[^>]+>", " ", text or ""))
    text = re.sub(r"\s+", " ", text).strip()
    if limit and len(text) > limit:
        text = text[: limit - 1].rsplit(" ", 1)[0].rstrip(" ,.;:") + "…"
    return text


def norm_name(name: str) -> str:
    """Comparable form of a company name: 'Anyo Robotics Inc.' -> 'anyorobotics'."""
    return re.sub(r"[^\w]+", "", company_words(name).casefold())


def company_words(name: str) -> str:
    """The name without 'Inc.' and the like, words still apart."""
    return _SUFFIX.sub(" ", _ROUND_WORDS.sub("", clean(name)))


def domain_of(url: str | None) -> str | None:
    """The company's own domain, or None when the host is shared by many companies."""
    if not url:
        return None
    host = (urlsplit(url if "//" in url else f"//{url}").hostname or "").lower().removeprefix("www.")
    if not host or "." not in host:
        return None
    if any(host == s or host.endswith("." + s) for s in SHARED_HOSTS):
        return None
    return host


def x_status(url: str | None) -> tuple[str, str] | None:
    """(handle, status id) from an X link. Copes with links pasted twice in a row."""
    m = _X_STATUS.search(url or "")
    return (m.group(1), m.group(2)) if m else None


def x_date(url: str | None) -> date | None:
    """X post ids contain their own timestamp, so the date cannot be misreported."""
    s = x_status(url)
    if not s or len(s[1]) < 15:
        return None
    return datetime.fromtimestamp(((int(s[1]) >> 22) + 1288834974657) / 1000, UTC).date()


def x_url(url: str | None) -> str | None:
    s = x_status(url)
    return f"https://x.com/{s[0]}/status/{s[1]}" if s else None


def github_owner(url: str | None) -> str | None:
    m = re.search(r"github\.com/([A-Za-z0-9-]+)", url or "")
    return m.group(1).lower() if m else None


def to_date(value: str | float | None) -> date | None:
    """Accepts ISO, RSS, 'December 16, 2026' and epoch seconds."""
    if value in (None, ""):
        return None
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value).date()
    value = value.strip()
    for parse in (
        lambda v: datetime.fromisoformat(v.replace("Z", "+00:00")).date(),
        lambda v: datetime.strptime(v, "%B %d, %Y").date(),
        lambda v: parsedate_to_datetime(v).date(),
    ):
        try:
            return parse(value)
        except (ValueError, TypeError):
            continue
    return None


def compact_number(value: str) -> int | None:
    """'1.6M' -> 1600000"""
    m = re.fullmatch(r"([\d.,]+)\s*([KMB]?)", value.strip(), re.IGNORECASE)
    if not m:
        return None
    scale = {"": 1, "K": 1_000, "M": 1_000_000, "B": 1_000_000_000}[m.group(2).upper()]
    return int(float(m.group(1).replace(",", "")) * scale)


def has_term(text: str, terms: list[str]) -> str | None:
    """First configured term found as a whole word. A trailing * matches any ending."""
    for term in terms:
        body = re.escape(term.rstrip("*"))
        tail = r"\w*" if term.endswith("*") else ""
        if re.search(rf"(?<!\w){body}{tail}(?!\w)", text, re.IGNORECASE):
            return term.rstrip("*")
    return None
