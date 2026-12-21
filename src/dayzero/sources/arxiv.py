"""New robotics papers from arXiv that come with code, data or a project page."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET

from ..models import Person, Section, Signal
from ..text import clean, github_owner, to_date

URL = "https://export.arxiv.org/api/query"
NS = {"a": "http://www.w3.org/2005/Atom", "x": "http://arxiv.org/schemas/atom"}
LINK = re.compile(r"https?://[^\s,;)}\]]*(?:github\.com|github\.io|huggingface\.co)[^\s,;)}\]]*", re.IGNORECASE)


def fetch(ctx) -> list[Signal]:
    xml = ctx.http.get(
        URL, params={"search_query": ctx.settings.arxiv_query, "sortBy": "submittedDate", "sortOrder": "descending", "max_results": 200}
    ).text
    return [s for s in parse(xml) if s.published_at >= ctx.since("papers")]


def parse(xml: str) -> list[Signal]:
    out = []
    for e in ET.fromstring(xml).findall("a:entry", NS):
        arxiv_id = re.sub(r"v\d+$", "", e.findtext("a:id", "", NS).rsplit("/", 1)[-1])
        abstract = clean(e.findtext("a:summary", "", NS))
        links = LINK.findall(f"{abstract} {e.findtext('x:comment', '', NS)}")
        if not links:
            continue
        link = links[0].rstrip(".")
        title = clean(e.findtext("a:title", "", NS))
        authors = [clean(a.findtext("a:name", "", NS)) for a in e.findall("a:author", NS)]
        owner = github_owner(link)
        out.append(
            Signal(
                source="arxiv",
                key=arxiv_id,
                section=Section.PAPERS,
                company=title,
                title=title,
                url=f"https://arxiv.org/abs/{arxiv_id}",
                published_at=to_date(e.findtext("a:published", "", NS)),
                summary=clean(abstract, 280),
                ids={"arxiv": arxiv_id},
                people=[Person(name=n) for n in dict.fromkeys(authors[:2] + authors[-1:])],
                facts={"code": bool(owner), "project": link, "authors": len(authors)},
            )
        )
    return out
