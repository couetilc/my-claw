from unittest.mock import patch

import pytest
from django.utils import timezone

from events.models import Event
from events.scraper import compute_hash, fetch_events_json, parse_event, scrape, upsert_events


class TestParseEvent:
    def test_parses_title(self, single_raw_event):
        result = parse_event(single_raw_event)
        assert result["title"]
        assert isinstance(result["title"], str)

    def test_parses_date(self, single_raw_event):
        result = parse_event(single_raw_event)
        assert result["date"] is not None

    def test_parses_times(self, single_raw_event):
        result = parse_event(single_raw_event)
        # Times should be clean (no microseconds from epoch rounding)
        if result["start_time"]:
            assert result["start_time"].microsecond == 0

    def test_parses_event_url(self, single_raw_event):
        result = parse_event(single_raw_event)
        assert result["event_url"].startswith("https://www.spotspotspot.com/")

    def test_parses_ics_url(self, single_raw_event):
        result = parse_event(single_raw_event)
        assert result["ics_url"].endswith("?format=ical")

    def test_parses_description(self, single_raw_event):
        result = parse_event(single_raw_event)
        # Description should be plain text (no HTML tags)
        assert "<" not in result["description"] or result["description"] == ""

    def test_timezone_conversion(self):
        # 1774998000000 ms = 2026-03-31 23:00:00 UTC = 2026-03-31 19:00:00 EDT
        raw = {"title": "TZ Test", "startDate": 1774998000000, "endDate": 1775005200000, "fullUrl": "/events/tz"}
        result = parse_event(raw)
        from datetime import time as dt_time, date as dt_date
        assert result["date"] == dt_date(2026, 3, 31)
        assert result["start_time"] == dt_time(19, 0, 0)  # 7 PM Eastern, not 11 PM UTC
        assert result["end_time"] == dt_time(21, 0, 0)     # 9 PM Eastern

    def test_empty_body(self):
        raw = {"title": "No Body", "startDate": 1774998000000, "fullUrl": "/events/test"}
        result = parse_event(raw)
        assert result["description"] == ""


class TestComputeHash:
    def test_deterministic(self):
        data = {"title": "Test", "date": "2026-01-01"}
        assert compute_hash(data) == compute_hash(data)

    def test_different_input(self):
        assert compute_hash({"a": 1}) != compute_hash({"a": 2})


@pytest.mark.django_db
class TestUpsertEvents:
    def test_creates_new_events(self, single_raw_event):
        parsed = [parse_event(single_raw_event)]
        stats = upsert_events(parsed)
        assert stats["created"] == 1
        assert stats["found"] == 1
        assert Event.objects.count() == 1

    def test_skips_unchanged(self, single_raw_event):
        parsed = [parse_event(single_raw_event)]
        upsert_events(parsed)
        stats = upsert_events(parsed)
        assert stats["unchanged"] == 1
        assert stats["created"] == 0

    def test_updates_changed(self, single_raw_event):
        parsed = [parse_event(single_raw_event)]
        upsert_events(parsed)

        # Modify the event
        parsed[0]["description"] = "Updated description"
        stats = upsert_events(parsed)
        assert stats["updated"] == 1

    def test_multiple_events(self, events_json):
        all_raw = events_json.get("upcoming", []) + events_json.get("past", [])
        parsed = [parse_event(raw) for raw in all_raw]
        stats = upsert_events(parsed)
        assert stats["found"] == len(parsed)
        assert stats["created"] == len(parsed)

    def test_skips_empty_event_url(self):
        parsed = [{"title": "No URL", "date": "2026-01-01", "event_url": "", "start_time": None, "end_time": None, "description": "", "image_url": "", "ics_url": ""}]
        stats = upsert_events(parsed)
        assert stats["found"] == 1
        assert stats["created"] == 0
        assert Event.objects.count() == 0


class TestFetchEventsJson:
    def test_fetches_and_returns_events(self, events_json):
        with patch("events.scraper.httpx.get") as mock_get:
            mock_get.return_value.json.return_value = events_json
            mock_get.return_value.raise_for_status = lambda: None
            result = fetch_events_json()
            assert len(result) > 0
            mock_get.assert_called_once()


@pytest.mark.django_db
class TestScrape:
    def test_full_pipeline(self, events_json):
        raw_events = events_json.get("upcoming", []) + events_json.get("past", [])
        with patch("events.scraper.fetch_events_json", return_value=raw_events):
            stats = scrape()
            assert stats["found"] == len(raw_events)
            assert stats["created"] == len(raw_events)
            assert Event.objects.count() == len(raw_events)
