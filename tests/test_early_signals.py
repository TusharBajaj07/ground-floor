"""GitHub and hiring-thread leads: who gets through, and who may be shown."""

import json
from datetime import date, datetime

import httpx
import pytest

from dayzero import cards, findings, publish
from dayzero.http import Http
from dayzero.models import Section, Signal
from dayzero.sources import Context, github_orgs, hiring
from dayzero.store import Store

TODAY = date(2026, 12, 23)
ORG = {
    "login": "Acme-Robotics",
    "name": "Acme Robotics",
    "description": "We build robot arms that unload lorries.",
    "websiteUrl": "https://acme.example",
    "location": "Pune, India",
    "createdAt": "2026-12-10T08:00:00Z",
    "repositories": {"totalCount": 2},
}


@pytest.mark.parametrize(
    "change,kept",
    [
        ({}, True),
        ({"name": "Acme Robotics - toolkit"}, True),
        ({"name": "Delhi Robotics Club"}, False),
        ({"description": "Student-led drones at a university"}, False),
        ({"description": "Independent index of robots and robot makers"}, False),
        ({"description": ""}, False),
        ({"websiteUrl": "https://acme.github.io"}, False),
        ({"websiteUrl": None}, False),
        ({"websiteUrl": "https://robots.ac.uk"}, False),
        ({"repositories": {"totalCount": 900}}, False),
    ],
)
def test_only_company_like_organisations(change, kept):
    assert github_orgs.looks_like_company(ORG | change) is kept


@pytest.mark.parametrize(
    "site,kept",
    [
        ({"named": True, "registered": "2026-03-01"}, True),
        ({"named": True, "registered": None}, True),  # some registries publish no date
        ({"named": True, "registered": "2009-03-01"}, False),  # an old firm that only now opened an account
        ({"named": False, "registered": "2026-03-01"}, False),
    ],
)
def test_the_website_decides(site, kept):
    assert bool(github_orgs.build(ORG, site, TODAY)) is kept


def github(
    pages, rdap=lambda: httpx.Response(200, json={"events": [{"eventAction": "registration", "eventDate": "2026-05-01T00:00:00Z"}]})
):
    def handler(req):
        if req.url.host == "api.github.com":
            after = json.loads(req.content)["variables"]["after"]
            i = int(after or 0)
            info = {"hasNextPage": i + 1 < len(pages), "endCursor": str(i + 1)}
            return httpx.Response(200, json={"data": {"search": {"pageInfo": info, "nodes": pages[i]}}})
        if req.url.host == "rdap.org":
            return rdap()
        return httpx.Response(200, text="<h1>ACME</h1> robots that unload lorries")

    return Http("test", transport=httpx.MockTransport(handler), gap=0)


@pytest.fixture
def ctx(settings, monkeypatch):
    monkeypatch.setattr("dayzero.http.assert_public", lambda u: None)
    settings.github_queries = ["robot"]
    return lambda http: Context(http, settings, TODAY)


def test_reads_every_page_and_accepts_the_short_name(ctx):
    acme = ORG | {"name": "Acme Robotics"}
    long = ORG | {"login": "Unload-Robotics", "name": "Unload Robotics"}
    got = github_orgs.fetch(ctx(github([[acme], [{}, long]])))
    assert [s.company for s in got] == ["Unload Robotics"]  # "Acme" is too short to stand for the whole name
    assert got[0].section is Section.ABOUT and got[0].ids == {"github": "unload-robotics", "domain": "acme.example"}


def test_a_busy_registry_is_asked_again_tomorrow(ctx):
    org = ORG | {"login": "Unload-Robotics", "name": "Unload Robotics"}
    c = ctx(github([[org]], rdap=lambda: httpx.Response(429)))
    assert len(github_orgs.fetch(c)) == 1 and c.cache["websites"] == {}


POST = "Acme Robotics | Founding Engineer | ONSITE (Pune) | We build robot arms that unload lorries for warehouses. Robotics skills needed."


@pytest.mark.parametrize(
    "text,kept",
    [
        (POST, True),
        (POST.replace("Founding", "Senior"), False),  # nothing says it is early
        (POST + " We just closed our Series B.", False),
        (POST.replace("robot arms", "forms").replace("Robotics skills", "SQL"), False),
        ("I can refer you to a robotics robot company in stealth", False),
    ],
)
def test_hiring_posts(settings, text, kept):
    hit = {"objectID": "2", "parent_id": 1, "comment_text": text, "created_at": "2026-12-03T10:00:00Z"}
    got = hiring.parse({"hits": [hit, hit | {"objectID": "3", "parent_id": 2}]}, 1, settings)
    assert bool(got) is kept
    if kept:
        assert got[0].company == "Acme Robotics" and got[0].summary == "We build robot arms that unload lorries for warehouses."


def test_leads_wait_for_claude(settings, tmp_path):
    now = datetime(2026, 12, 23, 6)
    lead = github_orgs.build(ORG, {"named": True, "registered": "2026-03-01"}, TODAY)
    lead.first_seen_at = now
    (card,) = cards.build([lead], settings, TODAY)
    assert card.lead_only and card.clue == "New GitHub account"

    store = Store(tmp_path / "d")
    store.add_signals([lead])
    offline = Http("test", transport=httpx.MockTransport(lambda r: httpx.Response(404)), gap=0)
    publish.write_agent_input(store, settings, now, offline)
    assert card.id in store.read("agent_input.json", {})["candidates"]
    publish.run(store, settings, now, tmp_path / "p", "https://g/r", "https://p/", http=offline)
    assert "Acme Robotics" not in (tmp_path / "p/index.html").read_text()

    checked = Signal(
        source="agent",
        key="acme",
        section=Section.ABOUT,
        company="Acme Robotics",
        title="Robot arms that unload lorries.",
        summary="Robot arms that unload lorries.",
        why="Two warehouses are testing it.",
        url="https://acme.example",
        published_at=lead.published_at,
        first_seen_at=now,
        ids=lead.ids,
    )
    store.add_signals([checked])
    publish.run(store, settings, now, tmp_path / "p", "https://g/r", "https://p/", http=offline)
    page = (tmp_path / "p/index.html").read_text()
    assert "Two warehouses are testing it." in page and "New GitHub account" in page


@pytest.mark.parametrize(
    "url,company,ok",
    [
        ("https://vectin.org/", "VECTIN Robotics", True),
        ("https://news.example/", "VECTIN Robotics", False),  # someone else's page must use the full name
        ("https://vectin.org/", "Other Robotics", False),
    ],
)
def test_a_company_may_use_its_short_name_on_its_own_site(monkeypatch, url, company, ok):
    monkeypatch.setattr("dayzero.http.assert_public", lambda u: None)
    http = Http("test", transport=httpx.MockTransport(lambda r: httpx.Response(200, text="<h1>VECTIN</h1> drones")), gap=0)
    assert findings.verify(url, company, http).ok is ok


@pytest.mark.parametrize("failures,ok", [(2, True), (3, False)])
def test_a_site_that_drops_a_connection_is_tried_again(monkeypatch, failures, ok):
    monkeypatch.setattr("dayzero.http.assert_public", lambda u: None)
    tries = []

    def flaky(req):
        tries.append(req)
        if len(tries) <= failures:
            raise httpx.ConnectError("no answer")
        return httpx.Response(200, text="<h1>Acme Robotics</h1>")

    http = Http("test", transport=httpx.MockTransport(flaky), gap=0)
    assert findings.verify("https://acme.example/", "Acme Robotics", http).ok is ok
    assert len(tries) == 3
