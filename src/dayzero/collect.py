"""Run every source. One failing never stops the others."""

from __future__ import annotations

import logging
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

from .http import Http
from .models import SourceHealth
from .settings import Settings
from .sources import SOURCES, Context
from .store import Store

log = logging.getLogger("dayzero")


def run(store: Store, settings: Settings, now: datetime, http: Http | None = None, sources=None) -> list[SourceHealth]:
    sources = {k: v for k, v in (sources or SOURCES).items() if k not in settings.disabled_sources}
    http = http or Http(settings.user_agent)
    cache = store.read("cache.json", {})
    known = {s.id for s in store.signals()}
    last_ok: dict[str, str] = {}
    for past in store.runs():
        last_ok |= {h["source"]: past["started"][:10] for h in past["sources"] if h["ok"]}

    def one(name: str):
        t = time.monotonic()
        try:
            ctx = Context(http, settings, now.date(), known, cache.setdefault(name, {}))
            return name, sources[name](ctx), None, time.monotonic() - t
        except Exception as e:  # any source may break in any way; that must stay its own problem
            log.warning("%s failed: %s: %s", name, type(e).__name__, e)
            return name, [], f"{type(e).__name__}: {e}"[:300], time.monotonic() - t

    for name in sources:
        cache.setdefault(name, {})
    health = []
    # Sources use different hosts, so running them side by side stays polite to each one.
    with ThreadPoolExecutor(max_workers=6) as pool:
        for name, signals, error, seconds in pool.map(one, sources):
            for s in signals:
                s.first_seen_at, s.baseline = now, name not in last_ok
            fresh = store.add_signals(signals)
            health.append(
                SourceHealth(
                    source=name,
                    ok=error is None,
                    fetched=len(signals),
                    new=len(fresh),
                    error=error,
                    seconds=round(seconds, 1),
                    last_ok=now.date() if error is None else last_ok.get(name),
                )
            )
            log.info("%-12s fetched=%-4d new=%-4d %.1fs", name, len(signals), len(fresh), seconds)
    store.write("cache.json", cache)
    store.add_run(now.isoformat(timespec="seconds"), health)
    return health
