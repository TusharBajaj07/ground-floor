"""Look up when a company's website was registered (free public registry data)."""

from __future__ import annotations

import logging

import httpx

from .http import Http
from .models import Signal
from .settings import Settings
from .store import Store

log = logging.getLogger("dayzero")


def domain_ages(signals: list[Signal], store: Store, settings: Settings, http: Http) -> None:
    """Adds facts['domain_registered'] in memory. Stored signals are never changed."""
    cache: dict[str, str | None] = store.read("domains.json", {})
    wanted = [s.ids["domain"] for s in signals if "domain" in s.ids and s.section.value == "launched" and s.facts.get("named", True)]
    todo = [d for d in dict.fromkeys(wanted) if d not in cache][: settings.limits.domain_lookups_per_run]

    for domain in todo:
        base = ".".join(domain.split(".")[-2:])
        try:
            events = http.get(f"https://rdap.org/domain/{base}", retries=1).json().get("events", [])
            cache[domain] = next((e["eventDate"][:10] for e in events if e.get("eventAction") == "registration"), None)
        except httpx.HTTPStatusError as e:
            if e.response.status_code in (400, 404):  # this registry has no public record
                cache[domain] = None
            else:  # busy: ask again next run
                log.info("registration date for %s: HTTP %s", domain, e.response.status_code)
        except (httpx.HTTPError, ValueError) as e:
            log.info("registration date for %s: %s", domain, type(e).__name__)
    store.write("domains.json", cache)
    for s in signals:
        if when := cache.get(s.ids.get("domain", "")):
            s.facts["domain_registered"] = when
