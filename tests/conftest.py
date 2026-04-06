import json
from pathlib import Path

import pytest

FIXTURES_DIR = Path(__file__).parent / "fixtures"


@pytest.fixture
def events_json():
    with open(FIXTURES_DIR / "spotspotspot_events.json") as f:
        return json.load(f)


@pytest.fixture
def single_raw_event(events_json):
    all_events = events_json.get("upcoming", []) + events_json.get("past", [])
    return all_events[0]
