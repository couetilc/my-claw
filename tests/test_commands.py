import json
from pathlib import Path
from unittest.mock import patch

import pytest
from django.core.management import call_command

from events.models import Event, ProcessEvent

FIXTURES_DIR = Path(__file__).parent / "fixtures"


@pytest.mark.django_db
class TestScrapeEventsCommand:
    def _mock_fetch(self):
        with open(FIXTURES_DIR / "spotspotspot_events.json") as f:
            data = json.load(f)
        return data.get("upcoming", []) + data.get("past", [])

    def test_creates_events(self):
        with patch("events.scraper.fetch_events_json", side_effect=lambda: self._mock_fetch()):
            call_command("scrape_events")

        assert Event.objects.count() > 0

    def test_creates_scrape_process_event(self):
        with patch("events.scraper.fetch_events_json", side_effect=lambda: self._mock_fetch()):
            call_command("scrape_events")

        pe = ProcessEvent.objects.filter(kind="scrape").last()
        assert pe is not None
        assert pe.status == "success"
        assert pe.duration_ms is not None
        assert pe.tags["target"] == "spotspotspot.com"
        assert pe.tags["found"] > 0

    def test_idempotent(self):
        with patch("events.scraper.fetch_events_json", side_effect=lambda: self._mock_fetch()):
            call_command("scrape_events")
            call_command("scrape_events")

        scrapes = ProcessEvent.objects.filter(kind="scrape").order_by("-started_at")
        second = scrapes[0]
        assert second.tags["unchanged"] == second.tags["found"]
        assert second.tags["created"] == 0

    def test_error_records_failure(self):
        with patch("events.management.commands.scrape_events.scrape", side_effect=RuntimeError("Network down")):
            with pytest.raises(RuntimeError, match="Network down"):
                call_command("scrape_events")

        pe = ProcessEvent.objects.filter(kind="scrape").last()
        assert pe.status == "error"
        assert "Network down" in pe.error_message
