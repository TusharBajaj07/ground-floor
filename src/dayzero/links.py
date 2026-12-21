"""A link the editor spotted while scrolling, turned into a signal."""

from __future__ import annotations

import re
from datetime import datetime

from .http import Http
from .models import Section, Signal
from .text import clean, domain_of, x_date, x_status, x_url


def from_text(text: str, http: Http, now: datetime) -> Signal:
    """text is an issue's title and body: a link, and optionally 'Company: Name' and pasted words."""
    m = re.search(r"https://[^\s<>\"')\]]+", text)
    if not m:
        raise ValueError("no https link found")
    url = m.group(0).rstrip(".,")
    named = re.search(r"^\s*(?:company|name)\s*:\s*(.+)$", text, re.IGNORECASE | re.MULTILINE)
    pasted = clean(
        re.sub(r"^\s*(?:company|name|link|add)\s*:.*$", "", text.replace(m.group(0), ""), flags=re.IGNORECASE | re.MULTILINE), 400
    )
    ids, quote, title, day, unchecked = {}, pasted, "", now.date(), False
    if status := x_status(url):
        url = x_url(url)
        data = http.get("https://publish.twitter.com/oembed", params={"url": url, "omit_script": "1", "dnt": "true"}).json()
        body = re.search(r"<p[^>]*>(.*?)</p>", data.get("html", ""), re.DOTALL)
        title, quote, day = clean(data.get("author_name")), clean(body.group(1) if body else "", 400), x_date(url) or day
        ids = {"x_handle": status[0].lower(), "x_status": status[1]}
    elif "linkedin.com/" in url:  # not opened; the editor's own words stand in
        unchecked = True
    else:
        final, page = http.get_untrusted(url)
        title = (
            meta(page, "og:site_name")
            or meta(page, "og:title")
            or clean((re.search(r"<title[^>]*>(.*?)</title>", page, re.DOTALL) or [None, ""])[1])
        )
        quote = quote or clean(meta(page, "og:description") or meta(page, "description"), 400)
        ids = {"domain": d} if (d := domain_of(final)) else {}
    company = clean(named.group(1) if named else re.split(r"\s+[|–—·-]\s+", title)[0], 80)
    if not company:
        raise ValueError("could not tell which company this is; add a line 'Company: Name'")
    return Signal(
        source="owner",
        key=url,
        section=Section.LAUNCHED,
        company=company,
        title=f"{company} launched",
        url=url,
        published_at=day,
        first_seen_at=now,
        quote=quote,
        x_post=url if status else None,
        ids=ids,
        facts={"unchecked": unchecked} | ({"label": "LinkedIn"} if unchecked else {}),
    )


def meta(page: str, name: str) -> str:
    for tag in re.findall(r"<meta\b[^>]*>", page, re.IGNORECASE):
        if re.search(rf"(?:property|name)=[\"']{re.escape(name)}[\"']", tag, re.IGNORECASE) and (
            c := re.search(r"content=\"([^\"]*)\"|content='([^']*)'", tag, re.IGNORECASE)
        ):
            return clean(c.group(1) or c.group(2))
    return ""
