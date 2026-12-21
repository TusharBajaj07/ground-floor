"""History as plain files: one JSON record per line, append only."""

from __future__ import annotations

import json
import os
from collections.abc import Iterable
from pathlib import Path

from .models import Signal, SourceHealth


class Store:
    def __init__(self, root: Path):
        self.root = Path(root)

    def _lines(self, path: Path) -> list[dict]:
        return [json.loads(x) for x in path.read_text().splitlines() if x.strip()] if path.exists() else []

    def _append(self, path: Path, rows: Iterable[dict]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a") as f:
            f.writelines(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in rows)

    def signals(self) -> list[Signal]:
        return [Signal.model_validate(r) for p in sorted((self.root / "signals").glob("*.jsonl")) for r in self._lines(p)]

    def add_signals(self, signals: list[Signal]) -> list[Signal]:
        """Store the ones not seen before and return them."""
        known = {s.id for s in self.signals()}
        fresh = list({s.id: s for s in signals if s.id not in known}.values())
        by_month: dict[str, list[dict]] = {}
        for s in fresh:
            by_month.setdefault(f"{s.first_seen_at:%Y-%m}", []).append(s.model_dump(mode="json", exclude_defaults=True))
        for month, rows in by_month.items():
            self._append(self.root / "signals" / f"{month}.jsonl", rows)
        return fresh

    def runs(self) -> list[dict]:
        return self._lines(self.root / "runs.jsonl")

    def add_run(self, started: str, health: list[SourceHealth]) -> None:
        self._append(self.root / "runs.jsonl", [{"started": started, "sources": [h.model_dump(mode="json") for h in health]}])

    def read(self, name: str, default):
        path = self.root / name
        return json.loads(path.read_text()) if path.exists() else default

    def write(self, name: str, value) -> None:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(json.dumps(value, ensure_ascii=False, indent=1, sort_keys=True) + "\n")
        os.replace(tmp, path)

    def append(self, name: str, rows: list[dict]) -> None:
        if rows:
            self._append(self.root / name, rows)
