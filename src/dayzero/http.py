"""One polite HTTP client: named, rate limited per host, two retries."""

from __future__ import annotations

import ipaddress
import socket
import threading
import time
from urllib.parse import urljoin, urlsplit

import httpx

MIN_GAP = {"export.arxiv.org": 3.0, "efts.sec.gov": 0.5, "huggingface.co": 0.06, "rdap.org": 0.7}
MAX_BYTES = 8_000_000


class Http:
    def __init__(self, user_agent: str, transport: httpx.BaseTransport | None = None, gap: float = 0.35):
        self._client = httpx.Client(headers={"User-Agent": user_agent}, timeout=20, transport=transport)
        self._last: dict[str, float] = {}
        self._gap = gap
        self._lock = threading.Lock()

    def _wait(self, host: str) -> None:
        """Book the next free slot for this host, then sleep until it (safe across threads)."""
        gap = MIN_GAP.get(host, self._gap) if self._gap else 0
        with self._lock:
            slot = max(time.monotonic(), self._last.get(host, 0) + gap)
            self._last[host] = slot
        time.sleep(max(0, slot - time.monotonic()))

    def get(self, url: str, params: dict | None = None, retries: int = 2) -> httpx.Response:
        for attempt in range(retries + 1):
            self._wait(urlsplit(url).hostname or "")
            try:
                r = self._client.get(url, params=params, follow_redirects=True)
                if r.status_code not in (429, 500, 502, 503, 504) or attempt == retries:
                    r.raise_for_status()
                    return r
            except httpx.TransportError:
                if attempt == retries:
                    raise
            if self._gap:
                time.sleep(2 * (attempt + 1))
        raise RuntimeError("unreachable")

    def post(self, url: str, body: dict, headers: dict | None = None) -> httpx.Response:
        self._wait(urlsplit(url).hostname or "")
        r = self._client.post(url, json=body, headers=headers)
        r.raise_for_status()
        return r

    def get_untrusted(self, url: str, max_hops: int = 4, retries: int = 2) -> tuple[str, str]:
        """Fetch a link supplied by the agent or a stranger's page: (final url, text).

        A small company's site that doesn't answer once must not cost it its place.
        """
        for attempt in range(retries):
            try:
                return self._fetch_untrusted(url, max_hops)
            except httpx.TransportError:
                if self._gap:
                    time.sleep(3 * (attempt + 1))
        return self._fetch_untrusted(url, max_hops)

    def _fetch_untrusted(self, url: str, max_hops: int) -> tuple[str, str]:
        """One attempt.

        Every hop must be https on a public address, so a crafted link cannot
        reach the build machine's own network.
        """
        for _ in range(max_hops + 1):
            assert_public(url)
            self._wait(urlsplit(url).hostname or "")
            with self._client.stream("GET", url, follow_redirects=False) as r:
                if r.is_redirect:
                    url = urljoin(url, r.headers["location"])
                    continue
                r.raise_for_status()
                body = b""
                for chunk in r.iter_bytes():
                    body += chunk
                    if len(body) > MAX_BYTES:
                        break
                return url, body.decode(r.encoding or "utf-8", errors="replace")
        raise ValueError("too many redirects")


def assert_public(url: str) -> None:
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname or parts.username or parts.port not in (None, 443):
        raise ValueError("only plain https links are allowed")
    for info in socket.getaddrinfo(parts.hostname, 443, proto=socket.IPPROTO_TCP):
        if not ipaddress.ip_address(info[4][0]).is_global:
            raise ValueError("link points to a private address")
