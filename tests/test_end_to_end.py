"""A full offline day: collect from saved responses, take Claude's file, build the page."""

import json
import re
from datetime import datetime, timedelta

import httpx
import pytest

from dayzero import collect, publish
from dayzero import http as http_mod
from dayzero.http import Http
from dayzero.models import Card, Evidence, Section
from dayzero.scorecard import same
from dayzero.store import Store

DAY1 = datetime(2026, 12, 22, 5, 13)
REPO, PAGE = "https://github.com/o/r", "https://o.github.io/r/"


def make_http(fx, down=(), extra=None):
    def handler(req):
        host, path = req.url.host, req.url.path
        if host in down:
            return httpx.Response(500)
        if extra and host in extra:
            return httpx.Response(200, text=extra[host])
        if host == "www.launchvideo.com":
            return httpx.Response(200, text=fx("launchvideo_india.md"))
        if host == "doomers.ai":
            if path.endswith(("robotics.md", "chips.md")):
                return httpx.Response(200, text=fx("doomers_robotics.md") if "robotics" in path else "")
            return httpx.Response(200, text=fx("doomers_aktoria.md") if "aktoria" in path else "from 900 followers")
        if host == "hn.algolia.com":
            return httpx.Response(200, json=fx("hn_show.json"))
        if host == "api.bsky.app":
            return httpx.Response(200, json=fx("bluesky.json"))
        if host == "yc-oss.github.io":
            if path.endswith("meta.json"):
                return httpx.Response(200, json={"batches": {"winter-2027": {}}})
            return httpx.Response(200, json=fx("yc_winter_2027.json"))
        if host == "huggingface.co":
            if path.endswith("/overview"):
                return httpx.Response(200, json=fx("hf_org.json")) if "aprilrobotics" in path else httpx.Response(404)
            if path.endswith("daily_papers"):
                return httpx.Response(200, json=fx("hf_papers.json"))
            return httpx.Response(200, json=fx("hf_datasets.json") if path.endswith("datasets") else [])
        if host == "efts.sec.gov":
            return httpx.Response(200, json=fx("formd.json"))
        if host == "export.arxiv.org":
            return httpx.Response(200, text=fx("arxiv.xml"))
        if host == "entrackr.com":
            return httpx.Response(200, text=fx("entrackr.xml"))
        if host == "api.github.com":
            return httpx.Response(200, json={"data": {"search": {"pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": []}}})
        if host == "techcrunch.com":
            return httpx.Response(200, text=fx("techcrunch.xml"))
        return httpx.Response(404)

    return Http("test", transport=httpx.MockTransport(handler), gap=0)


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path / "data")


def test_full_day(store, settings, fx, tmp_path):
    http = make_http(fx)
    health = collect.run(store, settings, DAY1, http)
    assert all(h.ok for h in health), [h for h in health if not h.ok]
    messages = publish.run(store, settings, DAY1, tmp_path / "public", REPO, PAGE, http=http)
    page = (tmp_path / "public/index.html").read_text()
    for name in ("Aktoria Robotics", "Neocambrian AI", "Phase Robotics", "Minoic Intelligence"):
        assert name in page
    assert "Anyo Robotics" not in page  # an early signal waits until Claude has checked it
    assert "New today" not in page
    assert "Aktoria" in messages["daily"] and "weekly" not in messages
    assert 'data-view="week"' in page and 'data-view="month"' in page and "<b>21 votes</b>" in page and "<b>1 vote</b>" in page
    assert re.search(r'class="launch" id="l-[^"]+" data-day="2026-12-\d\d"', page)
    for f in ("digests.html", "method.html", "cards.json", "static/style.css"):
        assert (tmp_path / "public" / f).exists()


def test_one_source_down_does_not_stop_the_rest(store, settings, fx, tmp_path):
    http = make_http(fx, down=("huggingface.co", "doomers.ai"))
    health = {h.source: h for h in collect.run(store, settings, DAY1, http)}
    assert not health["huggingface"].ok and health["yc"].ok and health["launchvideo"].ok
    publish.run(store, settings, DAY1, tmp_path / "p", REPO, PAGE, http=http)
    assert "Could not reach" in (tmp_path / "p/index.html").read_text()


def test_rerun_changes_nothing_and_sends_nothing(store, settings, fx, tmp_path):
    http = make_http(fx)
    collect.run(store, settings, DAY1, http)
    assert publish.run(store, settings, DAY1, tmp_path / "p", REPO, PAGE, http=http)
    before = len(store.signals())
    collect.run(store, settings, DAY1 + timedelta(hours=3), http)
    assert len(store.signals()) == before
    assert publish.run(store, settings, DAY1, tmp_path / "p", REPO, PAGE, http=http) == {}


def test_second_day_marks_only_what_is_new(store, settings, fx, tmp_path, monkeypatch):
    monkeypatch.setattr(http_mod, "assert_public", lambda u: None)
    http = make_http(fx, extra={"fresh.example": "Fresh Robotics by Ada Rao", "rdap.org": "{}"})
    collect.run(store, settings, DAY1, http)
    publish.write_agent_input(store, settings, DAY1, http)
    publish.run(store, settings, DAY1, tmp_path / "p", REPO, PAGE, http=http)
    day2 = DAY1 + timedelta(days=1)
    collect.run(store, settings, day2, http)
    f = tmp_path / "findings.json"
    item = {
        "company": "Fresh Robotics",
        "section": "launched",
        "what": "Robot arms for small bakeries.",
        "why": "Two bakeries already pay for it.",
        "published_at": "2026-12-22",
        "evidence": ["https://fresh.example/"],
    }
    f.write_text(
        json.dumps(
            {
                "date": "2026-12-23",
                "items": [item, item | {"company": "Ghost Co"}],
                "dismissed": [{"company": "Phase Robotics", "reason": "test"}],
            }
        )
    )
    messages = publish.run(store, settings, day2, tmp_path / "p", REPO, PAGE, f, http)
    page = (tmp_path / "p/index.html").read_text()
    assert page.count("New today") == 1 and "Two bakeries already pay" in page
    assert "Ghost Co" not in page and "Phase Robotics" not in page
    assert "Ghost Co" in (tmp_path / "p/method.html").read_text()
    assert "Fresh Robotics" in messages["daily"] and "Aktoria" not in messages["daily"]


def test_page_escapes_hostile_text(store, settings, fx, tmp_path):
    bad = fx("launchvideo_india.md").replace("Neocambrian AI", "Neo<script>alert(1)</script>cambrian AI")
    http = make_http(fx, extra={"www.launchvideo.com": bad})
    collect.run(store, settings, DAY1, http)
    messages = publish.run(store, settings, DAY1, tmp_path / "p", REPO, PAGE, http=http)
    assert "<script>alert" not in (tmp_path / "p/index.html").read_text()
    # Quoted posts must not ping strangers from our issue tracker.
    assert not re.search(r"(?<!\w)@\w", messages["daily"])


def test_scorecard_names():
    assert same("Embo", "Embo AI") and same("Persim Labs", "Persim Labs") and not same("Enact", "Ena")


def test_only_live_sections_show_companies(store, settings, tmp_path):
    from dayzero import render

    def card(name, topic, section=Section.LAUNCHED):
        return Card(id=name.lower(), section=section, company=name, headline=name, day=DAY1.date(), clue="Launch post", topics=[topic])

    render.site(tmp_path / "p", store, [card("Armco", "Robotics"), card("Dieco", "Chips")], settings, DAY1, REPO)
    page = (tmp_path / "p/index.html").read_text()
    assert "Armco" in page and "Dieco" not in page and page.count("coming soon") == 4
    assert "Dieco" in (tmp_path / "p/cards.json").read_text()  # still collected


def test_papers_sit_inside_robotics(store, settings, tmp_path):
    from dayzero import render

    paper = Card(id="p", section=Section.PAPERS, company="Grasping paper", headline="x", day=DAY1.date(), clue="Paper", topics=[], votes=5)
    paper.evidence = [Evidence(source="arxiv", url="https://arxiv.org/abs/1", label="arXiv")]
    render.site(tmp_path / "p", store, [paper], settings, DAY1, REPO)
    page = (tmp_path / "p/index.html").read_text()
    robotics = page[page.index('<section class="news wrap" id="robotics"') : page.index("</section>")]
    assert "Grasping paper" in robotics
    # A changed style file gets a new address, so a browser can't reuse an old copy.
    assert re.search(r"style\.css\?v=[0-9a-f]{10}", page) and re.search(r"page\.js\?v=[0-9a-f]{10}", page)
    assert [s.name for s in settings.sectors] == ["Robotics", "Enterprise AI", "Semiconductors", "Defence", "Space"]
