"""US Form D filings: the notice a company files soon after a private fundraise.

SEC's search gives name, date and place. The amount and directors sit behind a
page that asks for a contact address, which this tool does not send.
"""

from __future__ import annotations

import re

from ..models import Section, Signal
from ..text import clean, to_date

URL = "https://efts.sec.gov/LATEST/search-index"
FUND = re.compile(
    r"\b(fund|funds|l\.?p\.?|series of|spv|syndicate|partners|capital|ventures|holdings|invest\w*|trust|avsf|agc)\b", re.IGNORECASE
)


def fetch(ctx) -> list[Signal]:
    found = {}
    for q in ctx.settings.formd_queries:
        data = ctx.http.get(
            URL,
            params={
                "q": q,
                "forms": "D",
                "dateRange": "custom",
                "startdt": ctx.since("about_to_launch").isoformat(),
                "enddt": ctx.today.isoformat(),
            },
        ).json()
        found |= {s.key: s for s in parse(data)}
    return list(found.values())


def parse(data: dict) -> list[Signal]:
    out = []
    for hit in data["hits"]["hits"]:
        src = hit["_source"]
        if src.get("form") != "D":  # amendments are old news
            continue
        name = clean(re.sub(r"\s*\(CIK.*", "", src["display_names"][0]))
        # '3C' marks an investment fund; the name check catches vehicles that omit it.
        if any(i.startswith("3C") for i in src.get("items") or []) or FUND.search(name):
            continue
        cik = src["ciks"][0].lstrip("0")
        place = (src.get("biz_locations") or [None])[0]
        out.append(
            Signal(
                source="formd",
                key=src["adsh"],
                section=Section.ABOUT,
                company=name,
                title=f"{name} filed notice of a private fundraise",
                url=f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={cik}&type=D",
                published_at=to_date(src["file_date"]),
                country=f"{place}, USA" if place else "USA",
                summary="Filed a Form D with the US regulator, the notice companies give after raising money privately.",
                ids={"cik": cik},
                facts={"filing": True},
            )
        )
    return out
