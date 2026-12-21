from __future__ import annotations

import argparse
import logging
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from . import collect, links, publish, scorecard
from . import settings as settings_mod
from .http import Http
from .store import Store

IST = ZoneInfo("Asia/Kolkata")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="dayzero")
    p.add_argument("--data", type=Path, default=Path("data"))
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("collect", help="read every source and store what is new")
    pub = sub.add_parser("publish", help="check Claude's findings, build the page and the digests")
    pub.add_argument("--out", type=Path, default=Path("public"))
    pub.add_argument("--findings", type=Path)
    pub.add_argument("--messages", type=Path, help="folder to write digest text into")
    pub.add_argument("--repo-url", default="https://github.com/TusharBajaj07/ground-floor")
    pub.add_argument("--page-url", default="https://tusharbajaj07.github.io/ground-floor/")
    sub.add_parser("scorecard", help="check known launches against our sources")
    link = sub.add_parser("add-link", help="add a link the editor spotted")
    link.add_argument("--file", type=Path, required=True, help="text holding the link")
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stderr)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    cfg, store, now = settings_mod.load(), Store(args.data), datetime.now(IST)
    if args.cmd == "collect":
        health = collect.run(store, cfg, now)
        publish.write_agent_input(store, cfg, now, Http(cfg.user_agent))
        return 0 if any(h.ok for h in health) else 1
    if args.cmd == "publish":
        messages = publish.run(store, cfg, now, args.out, args.repo_url, args.page_url, args.findings)
        for kind, text in messages.items():
            if args.messages:
                args.messages.mkdir(parents=True, exist_ok=True)
                (args.messages / f"{kind}.md").write_text(text)
    if args.cmd == "scorecard":
        r = scorecard.run(store, cfg, now, Http(cfg.user_agent))
        for row in r["launches"]:
            print(f"{row['company']:22} {row['announced']}  {', '.join(row['where']) or 'MISSED'}  {row['earlier'] or ''}")
        print(f"{r['found']} of {len(r['launches'])} findable")
    if args.cmd == "add-link":
        try:
            s = links.from_text(args.file.read_text(), Http(cfg.user_agent), now)
        except Exception as e:  # shown to the editor as a reply on the issue
            print(f"Could not add this link: {e}")
            return 1
        print(f"Added {s.company}." if store.add_signals([s]) else f"{s.company} was already in the feed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
