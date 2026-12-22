from datetime import date, datetime

import pytest

from dayzero import cards, match
from dayzero.models import Round, Section, Signal

TODAY = date(2026, 12, 22)
NOW = datetime(2026, 12, 22, 5)


def sig(source="launchvideo", company="Acme Robotics", day=TODAY, section=Section.LAUNCHED, **kw):
    kw.setdefault("url", f"https://{source}.example/{company}")
    kw.setdefault("title", f"{company} launched")
    return Signal(source=source, key=f"{company}{day}", company=company, section=section, published_at=day, first_seen_at=NOW, **kw)


NEW = {"followers": 900, "stage": "Seed"}


def names(got, section=Section.LAUNCHED):
    return [c.company for c in got if c.section is section]


def test_same_x_post_is_confirmed(settings):
    ids = {"x_status": "123456"}
    (c,) = cards.build([sig(ids=ids, facts=NEW), sig("doomers", "Acme", ids=ids, facts=NEW)], settings, TODAY)
    assert c.match == "confirmed" and len(c.evidence) == 2
    assert "seen in two independent places" not in c.proof  # both read the same post


def test_same_name_and_field_is_inferred_and_says_so(settings):
    (c,) = cards.build(
        [sig(facts=NEW), sig("huggingface", section=Section.ABOUT, facts={"account_created": "2026-06-08"})], settings, TODAY
    )
    assert c.match == "inferred" and c.section is Section.LAUNCHED
    assert any("probably" in r for r in c.reasons) and "seen in two independent places" in c.proof


def test_name_alone_never_joins(settings):
    a = sig(company="Nova", summary="robot arms", facts=NEW)
    b = sig("yc", company="Nova", summary="payroll for clinics")
    assert len(match.group([a, b], settings)) == 2


@pytest.mark.parametrize(
    "change",
    [
        {"company": "NVIDIA"},
        {"facts": NEW | {"stage": "Series C+"}},
        {"facts": NEW | {"followers": 90_000}},
        {"facts": {"followers": 900}},  # a single weak clue is not enough
        {"facts": NEW | {"launches_on_record": 4}},
    ],
)
def test_not_a_new_company(settings, change):
    assert names(cards.build([sig(**{"facts": NEW} | change)], settings, TODAY)) == []


@pytest.mark.parametrize("launch_name,shown", [("SE3 Labs", False), ("SE3 Labs, Inc.", False), ("Other Labs", True)])
def test_a_launch_of_any_age_rules_out_an_early_signal(settings, launch_name, shown):
    early = sig("huggingface", "SE3 Labs", section=Section.ABOUT, facts={"account_created": "2026-10-06"}, summary="Robot data")
    old = sig(company=launch_name, day=date(2026, 11, 9), facts=NEW)
    assert bool(names(cards.build([early], settings, TODAY), Section.ABOUT))
    assert bool(names(cards.build([early, old], settings, TODAY), Section.ABOUT)) is shown


def test_dismissed_by_claude(settings):
    assert names(cards.build([sig(facts=NEW)], settings, TODAY, {"acmerobotics": "founded 2009"})) == []


def test_order_is_day_then_proof_and_ignores_views(settings):
    d1 = date(2026, 12, 20)
    got = cards.build(
        [
            sig(company="Old Robotics", day=d1, facts=NEW | {"views": 9_000_000, "code": True, "video": True}),
            sig(company="Loud Robotics", facts=NEW | {"views": 5_000_000}),
            sig(company="Quiet Robotics", facts=NEW | {"views": 10, "video": True}),
        ],
        settings,
        TODAY,
    )
    assert names(got) == ["Quiet Robotics", "Loud Robotics", "Old Robotics"]


def test_old_items_leave_the_page(settings):
    assert cards.build([sig(day=date(2026, 10, 1), facts=NEW)], settings, TODAY) == []


def test_money_merges_reports_and_flags_tracked_investor(settings):
    a = sig(
        "entrackr",
        section=Section.MONEY,
        title="Acme Robotics raises $6 Mn",
        summary="led by Accel with Lightspeed",
        round=Round(company="Acme Robotics", amount="$6 Mn", lead="Accel"),
    )
    b = sig("techcrunch", section=Section.MONEY, round=Round(company="Acme Robotics", amount="$6M", round_type="seed"))
    (c,) = cards.build([a, b], settings, TODAY)
    assert (c.round.lead, c.round.round_type, c.tracked_investor) == ("Accel", "seed", "Accel, Lightspeed")


def test_india_from_country_or_text(settings):
    assert cards.build([sig(country="India", facts=NEW)], settings, TODAY)[0].india
    assert not cards.build([sig(country="Indiana, USA", facts=NEW)], settings, TODAY)[0].india


def test_late_find_is_not_called_new(settings):
    assert not cards.build([sig(day=date(2026, 12, 1), facts=NEW)], settings, TODAY)[0].new_today


def test_baseline_is_not_called_new(settings):
    s = sig(facts=NEW)
    assert cards.build([s], settings, TODAY)[0].new_today
    assert not cards.build([s.model_copy(update={"baseline": True})], settings, TODAY)[0].new_today


def test_off_topic_listing_is_left_out(settings):
    off = sig(company="Vmco", title="Vmco", summary="Persistent Linux machines for agents", facts=NEW | {"sector": "chips"})
    on = sig(company="Dieco", title="Dieco", summary="A chip for robots", facts=NEW | {"sector": "chips"})
    assert [c.company for c in cards.build([off, on], settings, TODAY)] == ["Dieco"]


def test_claude_item_joins_the_card_it_was_written_for(settings):
    post = sig(source="bluesky", company="Minoic Intelligence", title="Minoic", summary="Out of stealth", facts=NEW)
    agent = sig(source="agent", company="Minoic Intelligence", title="x", summary="Runs quarries.", facts={"card": "minoicintelligence"})
    assert len(cards.build([post, agent], settings, TODAY)) == 1
    other = agent.model_copy(update={"facts": {}})
    assert len(match.group([post, other], settings)) == 2  # a name alone never joins


def test_claude_links_name_the_site_they_open(settings):
    s = sig(source="agent", url="https://www.siliconangle.com/x", facts=NEW)
    assert cards.evidence([s])[0].label == "siliconangle.com"
    assert cards.site_name("https://x.com/a/status/1") == "X post" and cards.site_name("https://techcrunch.com/a") == "techcrunch.com"


@pytest.mark.parametrize(
    "name, shown",
    [
        ("Amazon Frontier AI & Robotics", False),
        ("Physical AI 2026 Toy Blocks Collection_NCHU", False),
        ("Simplexity Robotics", True),
        ("Tesla Motors Robotics", False),
    ],
)
def test_divisions_and_class_projects_are_not_startups(settings, name, shown):
    got = cards.build([sig("huggingface", name, section=Section.ABOUT, facts={"account_created": "2026-11-17"})], settings, TODAY)
    assert names(got, Section.ABOUT) == ([name] if shown else [])


def paper(title, votes, day, arxiv):
    return sig(
        source="hf_papers", company=title, title=title, day=day, section=Section.PAPERS, ids={"arxiv": arxiv}, facts={"upvotes": votes}
    )


def test_papers_rank_by_the_latest_votes_within_the_period(settings):
    rows = [
        paper("Robot hands old", 500, date(2026, 12, 1), "1"),
        paper("Robot arms quiet", 3, date(2026, 12, 21), "2"),
        paper("Robot legs loud", 40, date(2026, 12, 20), "3"),
        paper("Robot eyes unvoted", 0, date(2026, 12, 22), "4"),
    ]
    got = cards.build(rows, settings, TODAY, votes={"2": 90})  # votes kept coming in after we stored the signal
    week = [c.company for c in cards.top_papers(got, TODAY, cards.WEEK)]
    month = [c.company for c in cards.top_papers(got, TODAY, cards.MONTH)]
    assert week == ["Robot arms quiet", "Robot legs loud"]
    assert month == ["Robot hands old", "Robot arms quiet", "Robot legs loud"]


def test_a_week_is_the_last_seven_days_including_today():
    assert cards.since(TODAY, cards.WEEK) == date(2026, 12, 16)
