"""Parsers, against trimmed copies of real responses saved on 22 Dec 2026."""

from datetime import date

import pytest

from dayzero.models import Section
from dayzero.sources import (
    arxiv,
    bluesky,
    doomers,
    formd,
    funding,
    hackernews,
    hf_papers,
    huggingface,
    launchvideo,
    yc,
)


def test_launchvideo(fx):
    got = {s.company: s for s in launchvideo.parse(fx("launchvideo_search.md"))}
    deep = got["DEEP Robotics"]
    assert deep.published_at == date(2026, 12, 16)
    assert deep.title == "DEEP Robotics launched LYNX P50"
    assert deep.ids["x_status"] == "2133147289694965875"
    assert deep.facts["stage"] == "Series C+" and deep.facts["views"] == 834_000


def test_launchvideo_drops_round_name_from_company_and_tags_india(fx):
    assert "Aktoria Robotics" in {s.company for s in launchvideo.parse(fx("launchvideo_recent.md"))}
    neo = next(s for s in launchvideo.parse(fx("launchvideo_india.md")) if s.company == "Neocambrian AI")
    assert neo.country == "India" and neo.published_at == date(2026, 12, 15)


def test_doomers_list_and_detail(fx):
    rows = {s.key: s for s in doomers.parse_list(fx("doomers_robotics.md"), "robotics")}
    assert len(rows) == 193
    april = rows["april-robotics"]
    assert april.published_at == date(2026, 11, 26)
    doomers.add_detail(april, fx("doomers_april.md"))
    assert april.ids == {"x_handle": "april_robotics", "x_status": "2125880141888774389"}
    assert april.quote.startswith("In under 6 months") and april.facts["followers"] == 1455


def test_doomers_round(fx):
    s = next(s for s in doomers.parse_list(fx("doomers_robotics.md"), "robotics") if s.key == "aktoria-robotics")
    doomers.add_detail(s, fx("doomers_aktoria.md"))
    assert (s.round.amount, s.round.round_type, s.round.lead) == ("$6M", "Seed", "Accel")
    assert s.facts["yc_batch"] == "S26"


def test_hackernews_keeps_only_on_topic_titles(fx, settings):
    names = [s.company for s in hackernews.parse(fx("hn_show.json"), settings)]
    assert "FirstLaw" in names and "Moonshi" not in names


def test_yc(fx, settings):
    got = {s.company: s for s in yc.parse(fx("yc_winter_2027.json"), settings)}
    assert got["Phase Robotics"].published_at == date(2026, 12, 18)
    assert "Risklytics" not in got


def test_huggingface_finds_april_robotics_before_launch(fx):
    row = next(r for r in fx("hf_datasets.json") if r["author"] == "aprilrobotics") | {"kind": "dataset"}
    org = fx("hf_org.json") | {"numDatasets": 1}
    s = huggingface.build("aprilrobotics", [row], org, date(2026, 10, 17))
    assert s.section is Section.ABOUT and s.published_at == date(2026, 10, 16)
    assert s.facts["account_created"] == "2026-02-15"
    assert s.title == "April Robotics uploaded its first robotics dataset"


@pytest.mark.parametrize(
    "change",
    [
        {"_id": "5e0000000000000000000000"},  # account created in 2019
        {"fullname": "University Robotics Club"},
        {"numDatasets": 1024},  # a benchmark dump
    ],
)
def test_huggingface_ignores(fx, change):
    row = next(r for r in fx("hf_datasets.json") if r["author"] == "aprilrobotics") | {"kind": "dataset"}
    assert huggingface.build("aprilrobotics", [row], fx("hf_org.json") | change, date(2026, 10, 17)) is None


def test_huggingface_tool_boilerplate_is_not_a_description():
    row = {"id": "acme/pick", "description": "This dataset was created using LeRobot. Dataset Structure meta/info.json: {...}"}
    assert huggingface.describe(row, "Acme") == ""


def test_formd_keeps_companies_not_funds(fx):
    assert [s.company for s in formd.parse(fx("formd.json"))] == ["Anyo Robotics Inc.", "Mondio Robotics, Inc."]


def test_arxiv_needs_code_or_project_page(fx):
    got = arxiv.parse(fx("arxiv.xml"))
    assert 0 < len(got) < 25 and all(s.facts["project"].startswith("http") for s in got)


def test_hf_papers(fx, settings):
    assert all(s.ids["arxiv"] == s.key for s in hf_papers.parse(fx("hf_papers.json"), settings))


@pytest.mark.parametrize(
    "title,body,want",
    [
        (
            "Deeptech startup Aktoria Robotics raises $6 million in seed round led by Accel",
            "",
            ("Aktoria Robotics", "$6 million", "seed", "Accel"),
        ),
        ("Kharesiya Brands raises Rs 20 Cr in maiden funding round", "", ("Kharesiya Brands", "Rs 20 Cr", "maiden", None)),
        (
            "Hyderabad defence startup Apollyon Dynamics raises Rs. 3 crore from Tonbo, HBL",
            "",
            ("Apollyon Dynamics", "Rs. 3 crore", None, None),
        ),
        (
            "Yu Foods Raises $7 Mn From Capitar Ventures",
            "As per sources, Capitar Ventures led the round.",
            ("Yu Foods", "$7 Mn", None, "Capitar Ventures"),
        ),
        (
            "Spacetech startup SpaceRelays raises Rs 8.58 Cr in pre-seed round led by Campus Fund",
            "Spacetech startup SpaceRelays",
            ("SpaceRelays", "Rs 8.58 Cr", "pre-seed", "Campus Fund"),
        ),
        (
            "Ex-special forces founders raise $12M to fight fires",
            "Prime Minute, a startup run partly by veterans, wants to",
            ("Prime Minute", "$12M", None, None),
        ),
    ],
)
def test_round_parsing(title, body, want):
    r = funding.parse_round(title, body)
    assert (r.company, r.amount, r.round_type, r.lead) == want


@pytest.mark.parametrize(
    "title",
    [
        "IIT Delhi incubator startups raise over $120 Mn since April 2025",
        "Funding and acquisitions in Indian startups this week [Dec 14- Dec 19]",
        "Robotics startup Microagi in talks to raise over $100 million at $1.1 billion valuation",
        "BharatPe secures RBI final authorisation for offline and online PA businesses",
    ],
)
def test_not_a_round(title):
    assert funding.parse_round(title) is None


def test_entrackr_feed(fx):
    assert all(s.round.amount and s.published_at for s in funding.parse(fx("entrackr.xml"), "entrackr", india=True))


def test_bluesky_takes_only_fresh_exits(fx, settings):
    got = {s.company for s in bluesky.parse(fx("bluesky.json"), settings)}
    assert {"Minoic Intelligence", "Instinct Robotics", "Reflection Robotics", "Embo", "Maven Robotics", "Dynamic Creatures"} <= got
    assert "XDOF" not in got  # looking back months later
    assert all(name[0].isupper() and len(name.split()) <= 4 for name in got), got


def test_bluesky_drops_adverts_added_by_feed_bots():
    raw = "KrateoSky exits stealth to lead aerial robotics\n\nMost hacked firms never notice. https://ads.example/x?utm=1 #robotics"
    assert bluesky.describe(raw, "KrateoSky") == "KrateoSky exits stealth to lead aerial robotics"
    assert (
        bluesky.describe("Acme is out of stealth.\n\nIts robot welds. Source: https://a.example", "Acme")
        == "Acme is out of stealth. Its robot welds."
    )


def test_huggingface_text_is_readable():
    row = {
        "id": "a/b",
        "description": "Three bimanual demonstrations captured with handheld grippers in a kitchen. Schema v3. 3.80 GB of parquet.",
    }
    assert huggingface.describe(row, "Acme") == "Three bimanual demonstrations captured with handheld grippers in a kitchen."
    assert huggingface.describe({"id": "a/b", "description": "这是一个机器人数据集" * 10}, "Acme") == ""
    assert huggingface.first_sentence("Spa-Bench failure atlas | 3 models -> wrong item. More text here to fill the line.") == ""
    assert huggingface.COPIED.search("This is a mirror of the KUAVO data")


def test_hackernews_ignores_games(settings):
    hit = {
        "title": "Show HN: End User, a game about smuggling AI chips",
        "objectID": "1",
        "created_at": "2026-12-20T00:00:00Z",
        "url": "https://x.example",
    }
    assert hackernews.parse({"hits": [hit]}, settings) == []


def test_huggingface_skips_accounts_without_a_real_name():
    rows = [{"id": "vla-robot-sorting/act", "createdAt": "2026-12-17T00:00:00Z", "kind": "model"}]
    org = {"_id": "69000000" + "0" * 16, "numUsers": 3, "numModels": 1, "numDatasets": 0}
    day = date(2026, 12, 22)
    assert huggingface.build("vla-robot-sorting", rows, org | {"fullname": "vla-robot-sorting"}, day) is None
    assert huggingface.build("dromos", rows, org | {"fullname": "Dromos Robotics"}, day).company == "Dromos Robotics"


def test_hf_papers_reads_every_page_of_both_months_and_keeps_votes(fx, settings):
    from datetime import date

    import httpx

    from dayzero.http import Http
    from dayzero.sources import Context

    rows, asked = fx("hf_papers.json"), []

    def handler(req):
        q = dict(req.url.params)
        asked.append((q.get("month"), q.get("p")))
        if q.get("month") == "2026-12" and q.get("p") == "0":
            return httpx.Response(200, json=rows * 4)  # a full page of 100+, so the next page is read
        return httpx.Response(200, json=rows[:2] if q.get("month") else rows)

    ctx = Context(Http("t", transport=httpx.MockTransport(handler), gap=0), settings, date(2026, 12, 22))
    got = hf_papers.fetch(ctx)
    assert ("2026-11", "0") in asked and ("2026-12", "1") in asked and ("2026-12", "2") not in asked
    assert got and ctx.cache["votes"] == {s.key: s.facts["upvotes"] for s in got}


@pytest.mark.parametrize(
    "amount,usd",
    [("$5.9M", 5_900_000), ("Rs 48 Cr", 5_647_059), ("₹77 crore", 9_058_824), ("$1.2B", 1_200_000_000), ("Undisclosed", 0), (None, 0)],
)
def test_round_sizes_compare_across_currencies(amount, usd):
    from dayzero.render import usd as to_usd

    assert to_usd(amount) == usd
