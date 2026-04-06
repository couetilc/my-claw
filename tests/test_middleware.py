from datetime import timedelta
from unittest.mock import patch, PropertyMock

import pytest
from django.test import Client, override_settings
from django.utils import timezone

from events.models import ProcessEvent
from my_claw.middleware import TimingMiddleware


@pytest.fixture
def client():
    return Client()


@pytest.mark.django_db
class TestTimingMiddleware:
    def test_logs_request_event(self, client):
        client.get("/")
        pe = ProcessEvent.objects.filter(kind="request").last()
        assert pe is not None
        assert pe.tags["method"] == "GET"
        assert pe.tags["path"] == "/"
        assert pe.tags["status"] == 200
        assert pe.duration_ms is not None

    def test_logs_error_status(self, client):
        client.get("/events/nonexistent/")
        pe = ProcessEvent.objects.filter(kind="request").last()
        assert pe.status == "error"
        assert pe.tags["status"] == 404

    def test_skips_static_paths(self, client):
        before = ProcessEvent.objects.filter(kind="request").count()
        client.get("/static/nonexistent.css")
        after = ProcessEvent.objects.filter(kind="request").count()
        assert after == before

    def test_prune_old_events(self, client, db):
        old_time = timezone.now() - timedelta(days=31)
        ProcessEvent.objects.create(
            started_at=old_time,
            pid=1,
            kind="request",
            status="success",
            duration_ms=10,
            tags={},
        )
        import my_claw.middleware as mw
        old_count = mw._request_count
        mw._request_count = 999
        try:
            client.get("/")
            assert not ProcessEvent.objects.filter(
                kind="request", started_at__lt=old_time + timedelta(seconds=1)
            ).exists()
        finally:
            mw._request_count = old_count

    def test_record_cold_start_handles_exception(self, db, caplog):
        caplog.set_level("DEBUG", logger="my_claw.middleware")
        mw = TimingMiddleware(lambda r: None)
        with patch("events.models.ProcessEvent.objects") as mock_objects:
            mock_objects.filter.side_effect = Exception("DB error")
            mw._record_cold_start(0)
        assert "Could not record cold start" in caplog.text

    def test_log_request_handles_exception(self, db, caplog):
        caplog.set_level("DEBUG", logger="my_claw.middleware")
        mw = TimingMiddleware(lambda r: None)
        with patch("events.models.ProcessEvent.objects") as mock_objects:
            mock_objects.filter.side_effect = Exception("DB error")
            from django.test import RequestFactory
            from unittest.mock import MagicMock
            req = RequestFactory().get("/")
            resp = MagicMock(status_code=200)
            mw._log_request(req, resp, 10)
        assert "Could not log request" in caplog.text

    def test_prune_handles_exception(self, db, caplog):
        caplog.set_level("DEBUG", logger="my_claw.middleware")
        mw = TimingMiddleware(lambda r: None)
        with patch("events.models.ProcessEvent.objects") as mock_objects:
            mock_objects.filter.side_effect = Exception("DB error")
            mw._prune_old_events()
        assert "Could not prune old events" in caplog.text

    def test_cold_start_skipped_when_no_process_event(self, db):
        import my_claw.middleware as mw
        from my_claw import _startup
        old_pk = _startup.process_event_pk
        _startup.process_event_pk = None
        mw._first_request_done = False
        try:
            c = Client()
            c.get("/")
            # Should not crash, just skip cold start recording
        finally:
            _startup.process_event_pk = old_pk
            mw._first_request_done = True

    def test_prune_with_nothing_to_delete(self, db):
        mw = TimingMiddleware(lambda r: None)
        # No old events exist — the `if deleted:` branch should be skipped
        mw._prune_old_events()

    def test_cold_start_recorded(self, db):
        import my_claw.middleware as mw
        from my_claw import _startup

        # Create a fresh process event and point _startup at it
        pe = ProcessEvent.objects.create(
            started_at=timezone.now(),
            pid=1,
            kind="process",
            status="running",
            tags={"mode": "web", "init_ms": 10},
        )
        old_pk = _startup.process_event_pk
        _startup.process_event_pk = pe.pk
        mw._first_request_done = False
        try:
            c = Client()
            c.get("/")
            pe.refresh_from_db()
            assert "cold_start_ms" in pe.tags
        finally:
            _startup.process_event_pk = old_pk
            mw._first_request_done = True
