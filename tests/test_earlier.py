from datetime import date, datetime, timedelta

import httpx
import pytest

from dayzero import earlier
from dayzero.http import Http
from dayzero.models import Card, Section
from dayzero.store import Store

NOW = datetime(2026, 12, 23, 6)
LISTED = """# Search results for: "SE3 Labs"

## SE3 Labs (score: 1.000)

https://www.launchvideo.com/directory/se3-labs

SE3 Labs launched with "Real-world environments for robots" on X on November 9, 2026.

- Category: AI & ML / Physical AI
- Launch date: November 9, 2026
- Launch post: https://x.com/paigeinsf/status/2119834758268026901

## World Labs Atlas (score: 0.338)

https://www.launchvideo.com/directory/world-labs

World Labs launched Atlas, "World models", on X on September 1, 2026.

- Launch date: September 1, 2026
- Launch post: https://x.com/theworldlabs/status/2094839756329041984
"""
PAGE = "Posted 2026-11-09 by @paigeinsf\n\n[Open on X](https://x.com/paigeinsf/status/2119834758268026901)\n\nToday we're launching"


def card(name, section=Section.ABOUT):
    return Card(id=name, section=section, company=name, headline=name, day=NOW.date(), clue="x")


def http(video, doomers, seen=None):
    def handler(req):
        if seen is not None:
            seen.append(str(req.url))
        return video if req.url.host == "www.launchvideo.com" else doomers

    return Http("test", transport=httpx.MockTransport(handler), gap=0)


GONE = httpx.Response(404)


@pytest.mark.parametrize(
    "video,doomers", [(httpx.Response(200, text=LISTED), GONE), (httpx.Response(200, text=""), httpx.Response(200, text=PAGE))]
)
def test_either_directory_is_enough(tmp_path, video, doomers):
    (s,) = earlier.find([card("SE3 Labs")], Store(tmp_path), NOW, http(video, doomers))
    assert s.published_at == date(2026, 11, 9) and s.section is Section.LAUNCHED
    assert s.ids["x_status"] == "2119834758268026901"


def test_a_similar_name_is_not_a_match(tmp_path):
    assert earlier.find([card("Humyn Labs")], Store(tmp_path), NOW, http(httpx.Response(200, text=LISTED), GONE)) == []


def test_asks_once_a_day_and_only_about_early_signals(tmp_path):
    store, seen = Store(tmp_path), []
    client = http(httpx.Response(200, text=""), GONE, seen)
    cards = [card("Anyo Robotics Inc."), card("Launched Co", Section.LAUNCHED)]
    earlier.find(cards, store, NOW, client)
    assert len(seen) == 2 and seen[1] == "https://doomers.ai/launches/anyo-robotics.md"
    earlier.find(cards, store, NOW, client)
    assert len(seen) == 2
    earlier.find(cards, store, NOW + timedelta(days=1), client)
    assert len(seen) == 4


def test_a_directory_being_down_neither_breaks_the_page_nor_counts_as_checked(tmp_path):
    store, seen = Store(tmp_path), []
    client = http(httpx.Response(503), httpx.Response(200, text=PAGE), seen)
    assert len(earlier.find([card("SE3 Labs"), card("Other")], store, NOW, client)) >= 1  # the other directory still counts
    assert len([u for u in seen if "launchvideo" in u]) == 1  # stop asking a site that is down
    assert store.read(earlier.CHECKS, {}) == {}


def test_accents_are_dropped_from_the_address(tmp_path):
    seen = []
    earlier.find([card("Aulë Labs Inc.")], Store(tmp_path), NOW, http(httpx.Response(200, text=""), GONE, seen))
    assert seen[1] == "https://doomers.ai/launches/aule-labs.md"
