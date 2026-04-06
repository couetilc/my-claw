import atexit
import os
import sys
from unittest.mock import patch, MagicMock

import pytest
from django.utils import timezone

from events.models import ProcessEvent


@pytest.mark.django_db
class TestEventsConfigReady:
    def _call_ready(self):
        from events.apps import EventsConfig
        config = EventsConfig("events", __import__("events"))
        config.ready()

    def _call_ready_and_get_exit_handler(self):
        """Call ready() and capture the atexit handler it registers."""
        registered = []
        with patch("atexit.register", side_effect=lambda fn: registered.append(fn)):
            self._call_ready()
        return registered[-1] if registered else None

    def test_birth_ns_parsed_from_env(self):
        with patch.dict(os.environ, {"PROCESS_BIRTH_NS": "1234567890000"}):
            self._call_ready()
        pe = ProcessEvent.objects.filter(kind="process").last()
        assert pe.tags.get("birth_ns") == 1234567890000

    def test_invalid_birth_ns_logged(self, caplog):
        with patch.dict(os.environ, {"PROCESS_BIRTH_NS": "not_a_number"}):
            self._call_ready()
        pe = ProcessEvent.objects.filter(kind="process").last()
        assert "birth_ns" not in pe.tags
        assert "Invalid PROCESS_BIRTH_NS" in caplog.text

    def test_skip_during_migrate(self):
        before = ProcessEvent.objects.filter(kind="process").count()
        original_argv = sys.argv[:]
        sys.argv = ["manage.py", "migrate"]
        try:
            self._call_ready()
        finally:
            sys.argv = original_argv
        after = ProcessEvent.objects.filter(kind="process").count()
        assert after == before

    def test_db_not_ready_logged(self, caplog):
        caplog.set_level("DEBUG", logger="events.apps")
        with patch("events.models.ProcessEvent.objects") as mock_objects:
            mock_objects.create.side_effect = Exception("no such table")
            self._call_ready()
        assert "Could not create ProcessEvent" in caplog.text

    def test_on_exit_handler_marks_success(self):
        exit_handler = self._call_ready_and_get_exit_handler()
        assert exit_handler is not None
        pe = ProcessEvent.objects.filter(kind="process").last()
        assert pe.status == "running"

        exit_handler()
        pe.refresh_from_db()
        assert pe.status == "success"

    def test_on_exit_preserves_non_running_status(self):
        exit_handler = self._call_ready_and_get_exit_handler()
        pe = ProcessEvent.objects.filter(kind="process").last()
        pe.status = "error"
        pe.save()

        exit_handler()
        pe.refresh_from_db()
        assert pe.status == "error"

    def test_on_exit_handles_db_error(self):
        exit_handler = self._call_ready_and_get_exit_handler()
        # Delete the PE so refresh_from_db fails
        ProcessEvent.objects.filter(kind="process").delete()
        # Should not raise
        exit_handler()
