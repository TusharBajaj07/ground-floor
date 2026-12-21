"""The agent's file is untrusted. These are the ways it could go wrong."""

import json
from datetime import date, datetime

import httpx
import pytest

from dayzero import findings, links
from dayzero import http as http_mod
from dayzero.http import Http, assert_public
from dayzero.text import x_date

NOW = datetime(2026, 12, 22, 8)
GOOD = {
    "company": "Acme Robotics",
    "section": "launched",
    "what": "Makes robot hands for factories.",
    "why": "First product, already shipping to customers.",
    "published_at": "2026-12-21",
    "people": [{"name": "Ada Rao", "role": "CEO"}, {"name": "Made Up"}],
    "evidence": ["https://acme.example/launch"],
}


@pytest.fixture
def http(monkeypatch, fx):
    def handler(req):
        if req.url.host == "publish.twitter.com":
            return httpx.Response(200, json=fx("oembed_april.json"))
        pages = {"acme.example": "<h1>Acme Robotics</h1> by Ada Rao", "other.example": "nothing here"}
        if req.url.host == "hop.example":
            return httpx.Response(302, headers={"location": "https://169.254.169.254/latest/meta-data"})
        return httpx.Response(200, text=pages[req.url.host]) if req.url.host in pages else httpx.Response(404)

    real = assert_public
    monkeypatch.setattr(http_mod, "assert_public", lambda u: None if ".example" in u else real(u))
    return Http("test", transport=httpx.MockTransport(handler), gap=0)


def run(settings, http, *items, candidates=None, **top):
    return findings.check(json.dumps({"date": "2026-12-22", "items": list(items)} | top), settings, http, NOW, candidates or {})


def test_good_item(settings, http):
    (s,), _, rejected = run(settings, http, GOOD)
    assert not rejected and s.company == "Acme Robotics" and s.why
    assert [p.name for p in s.people] == ["Ada Rao"]  # the invented founder is dropped


@pytest.mark.parametrize(
    "change,reason",
    [
        ({"evidence": ["https://other.example/x"]}, "names the company"),
        ({"evidence": ["https://gone.missing/x"]}, "names the company"),
        ({"evidence": ["https://hop.example/x"]}, "names the company"),  # redirect to a private address
        ({"evidence": ["http://acme.example/"]}, "evidence"),
        ({"evidence": ["javascript:alert(1)"]}, "evidence"),
        ({"evidence": []}, "evidence"),
        ({"what": "x" * 5000}, "what"),
        ({"section": "gossip"}, "section"),
        ({"run_this": "rm -rf /"}, "run_this"),
        ({"published_at": "2027-03-01"}, "future"),
        ({"published_at": "2026-01-01"}, "too old"),
        ({"company": "NVIDIA"}, "established"),
    ],
)
def test_bad_items_are_rejected_with_a_reason(settings, http, change, reason):
    accepted, _, rejected = run(settings, http, GOOD | change)
    assert not accepted and reason in rejected[0]["reason"]


def test_one_bad_item_does_not_sink_the_rest(settings, http):
    accepted, _, rejected = run(settings, http, GOOD | {"evidence": []}, GOOD)
    assert len(accepted) == len(rejected) == 1


def test_html_is_stripped(settings, http):
    (s,), _, _ = run(settings, http, GOOD | {"what": "Robots <script>alert(1)</script><img src=x onerror=y> for all"})
    assert "<" not in s.summary


@pytest.mark.parametrize("raw", ["", "not json", "[]", '{"date":"2026-12-22","extra":1}', "x" * 300_000])
def test_broken_files_never_raise(settings, http, raw):
    accepted, _, rejected = findings.check(raw, settings, http, NOW, {})
    assert not accepted and len(rejected) == 1


def test_linkedin_only_is_kept_but_marked(settings, http):
    (s,), _, _ = run(settings, http, GOOD | {"evidence": ["https://www.linkedin.com/posts/acme"]})
    assert s.facts["unchecked"] is True and s.people == []


def test_completing_a_card_keeps_its_identity(settings, http):
    (s,), _, _ = run(settings, http, GOOD | {"card": "acmerobotics"}, candidates={"acmerobotics": {"ids": {"hf": "acme"}}})
    assert s.ids["hf"] == "acme"


def test_x_post_date_comes_from_the_post(settings, http):
    post = "https://x.com/april_robotics/status/2125880141888774389"
    assert x_date(post) == date(2026, 11, 26)
    (s,), _, _ = run(settings, http, GOOD | {"company": "April Robotics", "x_post": post, "evidence": [post], "published_at": "2026-12-20"})
    assert s.published_at == date(2026, 11, 26) and s.x_post == post


def test_dismissed(settings, http):
    assert run(settings, http, dismissed=[{"company": "Tavus Inc.", "reason": "founded 2020"}])[1] == {"tavus": "founded 2020"}


@pytest.mark.parametrize(
    "url",
    [
        "https://127.0.0.1/",
        "https://localhost/",
        "https://10.0.0.4/",
        "https://169.254.169.254/",
        "http://example.com/",
        "https://user:pw@example.com/",
        "https://example.com:8443/",
        "file:///etc/passwd",
    ],
)
def test_private_addresses_are_refused(url):
    with pytest.raises((ValueError, OSError)):
        assert_public(url)


def test_owner_x_link(http):
    s = links.from_text("https://x.com/april_robotics/status/2125880141888774389", http, NOW)
    assert s.company == "April Robotics" and s.quote.startswith("In under 6 months") and s.published_at == date(2026, 11, 26)


def test_owner_linkedin_link_needs_a_name(http):
    with pytest.raises(ValueError):
        links.from_text("https://www.linkedin.com/posts/abc", http, NOW)
    s = links.from_text("Company: Acme Robotics\nhttps://www.linkedin.com/posts/abc\nWe are out!", http, NOW)
    assert s.company == "Acme Robotics" and s.quote == "We are out!" and s.facts["unchecked"]


def test_a_moved_card_does_not_waste_good_evidence(settings, http):
    accepted, _, rejected = run(settings, http, GOOD | {"card": "gone"})
    assert len(accepted) == 1 and not rejected and "card" not in accepted[0].facts


def test_funding_is_kept_only_when_the_page_says_it(settings, http, monkeypatch):
    page = "Acme Robotics by Ada Rao raised $12M led by Big Fund"
    monkeypatch.setattr(findings, "verify", lambda *a: findings.Result(ok=True, text=page))
    money = GOOD | {"section": "money"}
    (s,), _, _ = run(settings, http, money | {"raised": {"amount": "$12M", "round_type": "Seed", "lead": "Big Fund"}})
    assert (s.round.amount, s.round.lead) == ("$12M", "Big Fund")
    (s,), _, _ = run(settings, http, money | {"raised": {"amount": "$12M", "lead": "Invented Capital"}})
    assert s.round.lead is None
    accepted, _, rejected = run(settings, http, money | {"raised": {"amount": "$2M"}})
    assert not accepted and "amount" in rejected[0]["reason"]


@pytest.mark.parametrize("amount", ["Rs 77 crore", "₹77 crore", "Rs. 77 crore"])
def test_rupee_amounts_are_accepted(settings, http, monkeypatch, amount):
    monkeypatch.setattr(findings, "verify", lambda *a: findings.Result(ok=True, text="Acme Robotics raised INR 77 crore"))
    (s,), _, _ = run(settings, http, GOOD | {"section": "money", "raised": {"amount": amount}})
    assert s.round.amount == amount
