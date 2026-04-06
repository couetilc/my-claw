import time

import pytest
from django.utils import timezone

from events.models import Event, ProcessEvent


@pytest.mark.django_db
class TestEvent:
    def test_slug_auto_generated(self):
        e = Event.objects.create(
            title="Test Event",
            date="2026-04-05",
            event_url="https://example.com/test-1",
            source_hash="abc123",
            scraped_at=timezone.now(),
        )
        assert e.slug == "test-event-2026-04-05"

    def test_compute_hash_deterministic(self):
        data = {"title": "Foo", "date": "2026-01-01"}
        h1 = Event.compute_hash(data)
        h2 = Event.compute_hash(data)
        assert h1 == h2
        assert len(h1) == 64  # SHA-256 hex

    def test_compute_hash_changes_on_different_input(self):
        h1 = Event.compute_hash({"title": "Foo"})
        h2 = Event.compute_hash({"title": "Bar"})
        assert h1 != h2

    def test_slug_collision_appends_counter(self):
        e1 = Event.objects.create(
            title="Open Mic",
            date="2026-04-05",
            event_url="https://example.com/open-mic-1",
            source_hash="aaa",
            scraped_at=timezone.now(),
        )
        e2 = Event.objects.create(
            title="Open Mic",
            date="2026-04-05",
            event_url="https://example.com/open-mic-2",
            source_hash="bbb",
            scraped_at=timezone.now(),
        )
        assert e1.slug == "open-mic-2026-04-05"
        assert e2.slug == "open-mic-2026-04-05-1"

    def test_str(self):
        e = Event(title="Gig Night", date="2026-06-15")
        assert str(e) == "Gig Night (2026-06-15)"


@pytest.mark.django_db
class TestProcessEvent:
    def test_finish_sets_fields(self):
        pe = ProcessEvent.objects.create(
            started_at=timezone.now(),
            pid=1234,
            kind="scrape",
            status="running",
            tags={"target": "test"},
        )
        pe._start_monotonic = time.monotonic() - 0.15  # simulate 150ms
        pe.finish(status="success", found=10, created=5)

        pe.refresh_from_db()
        assert pe.status == "success"
        assert pe.finished_at is not None
        assert pe.duration_ms >= 100  # at least 100ms
        assert pe.tags["found"] == 10
        assert pe.tags["created"] == 5
        assert pe.tags["target"] == "test"  # original tags preserved

    def test_finish_error(self):
        pe = ProcessEvent.objects.create(
            started_at=timezone.now(),
            pid=1234,
            kind="scrape",
            status="running",
        )
        pe._start_monotonic = time.monotonic()
        pe.finish(status="error", error_message="Connection refused")

        pe.refresh_from_db()
        assert pe.status == "error"
        assert pe.error_message == "Connection refused"

    def test_finish_without_start_monotonic(self):
        pe = ProcessEvent.objects.create(
            started_at=timezone.now(),
            pid=1234,
            kind="scrape",
            status="running",
        )
        pe.finish(status="success")
        pe.refresh_from_db()
        assert pe.status == "success"
        assert pe.duration_ms is None  # no _start_monotonic → no duration

    def test_str(self):
        pe = ProcessEvent(
            kind="scrape", status="success", pid=42,
            started_at=timezone.now(),
        )
        s = str(pe)
        assert "scrape:success" in s
        assert "pid=42" in s
