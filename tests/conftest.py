import json
from datetime import date
from pathlib import Path

import pytest

from dayzero import settings as settings_mod

FIX = Path(__file__).parent / "fixtures"
TODAY = date(2026, 12, 22)


@pytest.fixture(autouse=True)
def github_token(monkeypatch):
    monkeypatch.setenv("GH_TOKEN", "test")


@pytest.fixture
def settings():
    return settings_mod.load()


@pytest.fixture
def fx():
    def read(name):
        text = (FIX / name).read_text()
        return json.loads(text) if name.endswith(".json") else text

    return read
