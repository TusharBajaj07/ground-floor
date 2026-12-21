"""Young organisations sharing robotics datasets or models on Hugging Face.

Companies often share data before they announce themselves, so this is the
earliest clue we have. It is only a clue: the page labels it as a guess.
"""

from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime

import httpx

from ..models import Section, Signal
from ..text import clean, norm_name, to_date

API = "https://huggingface.co/api"
KINDS = {
    "datasets": {"filter": "task_categories:robotics", "full": "true"},
    "models": {"pipeline_tag": "robotics"},
}
MAX_AGE_DAYS = 548  # 18 months
MAX_UPLOADS = 80  # beyond this it is a benchmark or a data dump
ACADEMIC = re.compile(
    r"universit|institut|college|school|academy|laborat|\bcourse|hackathon|student|\bclub\b|\bteam\b|benchmark|\bbench\b"
    r"|challenge|competition|community|projects?\b|group\b|workshop|tutorial|\btest|sjtu|\btum\b|robotum|\bhit\b|\bucu\b|\bmit\b|\beth\b|\bagent\b|^open|(?:fall|spring|winter|summer) ?20"
    r"|collection|\b20[2-9]\d\b",
    re.IGNORECASE,
)
COMPANY = re.compile(
    r"robot|\bai\b|-ai\b|\blabs?\b|labs\b|dynamics|systems|technolog|\binc\b|intelligence|motion|automation|industr", re.IGNORECASE
)
# Text that recording tools write by themselves. It says nothing about the company.
BOILERPLATE = re.compile(
    r"this dataset was created using \S+|dataset (?:structure|description|card)|meta/info\.json|homepage:.*|paper:.*|license:.*"
    r"|\[more information needed\]|\{.*",
    re.IGNORECASE,
)
# Someone re-uploading another group's data tells us nothing about the uploader.
COPIED = re.compile(r"\b(?:mirror|re-?upload|unofficial|copy) of\b|not (?:an |the )?official|非官方|不是官方", re.IGNORECASE)
HOBBY_ARM = re.compile(r"\bso-?(?:arm)?-?10[01]\b", re.IGNORECASE)  # a low-cost desk arm most learners start with
FOREIGN = re.compile(r"[\u0400-\u04ff\u3040-\u30ff\u4e00-\u9fff\uac00-\ud7af]")


def fetch(ctx) -> list[Signal]:
    uploads: dict[str, list[dict]] = {}
    for kind, params in KINDS.items():
        rows = ctx.http.get(f"{API}/{kind}", params=params | {"sort": "createdAt", "direction": "-1", "limit": "1000"}).json()
        for row in rows:
            if (to_date(row["createdAt"]) or date.min) >= ctx.since("about_to_launch"):
                uploads.setdefault(row["id"].split("/")[0], []).append(row | {"kind": kind[:-1]})
    orgs = ctx.cache.setdefault("hf_orgs", {})
    # Company-like names first, so the lookup budget goes where it is likeliest to pay off.
    unknown = sorted((a for a in uploads if a not in orgs), key=lambda a: not COMPANY.search(a))
    unknown = unknown[: ctx.settings.limits.org_lookups_per_run]
    with ThreadPoolExecutor(max_workers=6) as pool:
        orgs.update(zip(unknown, pool.map(lambda a: lookup(ctx.http, a), unknown), strict=False))
    built = (build(a, rows, orgs[a], ctx.today) for a, rows in uploads.items() if orgs.get(a))
    return [s for s in built if s]


def lookup(http, author: str) -> dict | None:
    """The organisation's public overview, or None when the account is a person."""
    try:
        o = http.get(f"{API}/organizations/{author}/overview", retries=1).json()
    except httpx.HTTPStatusError as e:
        if e.response.status_code in (400, 401, 403, 404):
            return None
        raise
    return {k: o.get(k) for k in ("_id", "fullname", "numUsers", "numModels", "numDatasets", "numFollowers")}


def created_on(object_id: str) -> date | None:
    """Hugging Face ids begin with their creation time, in hexadecimal seconds."""
    try:
        return datetime.fromtimestamp(int(object_id[:8], 16), UTC).date()
    except (ValueError, TypeError):
        return None


def build(author: str, rows: list[dict], org: dict, today: date) -> Signal | None:
    name = clean(org.get("fullname") or author)
    created = created_on(org.get("_id") or "")
    uploads = (org.get("numModels") or 0) + (org.get("numDatasets") or 0)
    if not created or (today - created).days > MAX_AGE_DAYS or uploads > MAX_UPLOADS or ACADEMIC.search(f"{name} {author}"):
        return None
    first = min(rows, key=lambda r: r["createdAt"])
    abouts = [describe(r, name) for r in rows]
    about = max(abouts, key=len, default="")
    # It must sound like a company, and either describe its data or have two people running it.
    if not COMPANY.search(name) or not (about or (org.get("numUsers") or 0) >= 2):
        return None
    # A bare handle such as "vla-robot-sorting" means nobody filled in a name: usually a class or hobby project.
    if re.fullmatch(r"[a-z0-9]+(?:[-_][a-z0-9]+)+", name):
        return None
    if any(COPIED.search(r.get("description") or "") for r in rows):
        return None
    if all(HOBBY_ARM.search(f"{r['id']} {r.get('description') or ''}") for r in rows):
        return None
    kind = first["kind"]
    if not about:
        subject = re.sub(r"[-_]+", " ", first["id"].split("/")[-1])
        about = f"Uploaded {len(rows)} robotics {kind}{'s' if len(rows) > 1 else ''}, starting with “{clean(subject, 60)}”."
    path = ("datasets/" if kind == "dataset" else "") + first["id"]
    newcomer = uploads <= len(rows)
    return Signal(
        source="huggingface",
        key=author,
        section=Section.ABOUT,
        company=name,
        title=f"{name} uploaded its first robotics {kind}" if newcomer else f"{name} is sharing robotics {kind}s",
        url=f"https://huggingface.co/{path}",
        published_at=to_date(first["createdAt"]),
        summary=about,
        ids={"hf": author.lower()},
        facts={
            "account_created": created.isoformat(),
            "members": org.get("numUsers") or 0,
            "uploads": uploads,
            "downloads": sum(r.get("downloads") or 0 for r in rows),
            "kind": kind,
            "demo_data": True,
        },
    )


def describe(row: dict, name: str) -> str:
    """The uploader's own words, minus tool boilerplate and repeated headings."""
    text = clean(row.get("description"), 400)
    repo = row["id"].split("/")[-1]
    for lead in (name, repo, name):
        if text and norm_name(text[: len(lead)]) == norm_name(lead):
            text = text[len(lead) :].lstrip(" :-–—")
    text = clean(BOILERPLATE.sub(" ", text), 400).strip(" .:-")
    if FOREIGN.search(text) or len(text) < 50:
        return ""
    return first_sentence(text)


def first_sentence(text: str) -> str:
    """Dataset cards run into schemas and file sizes, so keep a clean first sentence or nothing."""
    m = re.match(r"[A-Z].{40,200}?[.!?](?= [A-Z0-9]|$)", text + ("" if text.endswith("…") else "."))
    return "" if not m or re.search(r"[·|<>{}\[\]_]|->|https?:|\bv\d", m.group(0)) else m.group(0)
