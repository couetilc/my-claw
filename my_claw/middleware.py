import os
import time
import logging

logger = logging.getLogger(__name__)

# Counter for auto-prune
_request_count = 0
_first_request_done = False


class TimingMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        global _request_count, _first_request_done

        # Skip static files
        if request.path.startswith("/static/"):
            return self.get_response(request)

        start = time.monotonic()
        start_ns = time.time_ns()
        response = self.get_response(request)
        duration_ms = int((time.monotonic() - start) * 1000)

        # Record cold start on first request
        if not _first_request_done:
            _first_request_done = True
            self._record_cold_start(start_ns)

        # Write RequestLog as ProcessEvent(kind='request')
        self._log_request(request, response, duration_ms)

        # Auto-prune every 1000 requests
        _request_count += 1
        if _request_count % 1000 == 0:
            self._prune_old_events()

        return response

    def _record_cold_start(self, first_request_ns):
        try:
            from my_claw import _startup
            from events.models import ProcessEvent

            if _startup.process_event_pk:
                pe = ProcessEvent.objects.filter(pk=_startup.process_event_pk).first()
                if pe:
                    cold_start_ms = (first_request_ns - _startup.t0_ns) // 1_000_000
                    pe.tags = {**pe.tags, "cold_start_ms": cold_start_ms}
                    pe.save(update_fields=["tags"])
        except Exception:
            logger.debug("Could not record cold start", exc_info=True)

    def _log_request(self, request, response, duration_ms):
        try:
            from django.utils import timezone
            from events.models import ProcessEvent
            from my_claw import _startup

            parent_pk = _startup.process_event_pk
            parent = ProcessEvent.objects.filter(pk=parent_pk).first() if parent_pk else None

            ProcessEvent.objects.create(
                started_at=timezone.now(),
                duration_ms=duration_ms,
                pid=os.getpid(),
                parent=parent,
                kind="request",
                status="success" if response.status_code < 400 else "error",
                tags={
                    "method": request.method,
                    "path": request.path,
                    "status": response.status_code,
                },
            )
        except Exception:
            logger.debug("Could not log request", exc_info=True)

    def _prune_old_events(self):
        try:
            from django.utils import timezone
            from datetime import timedelta
            from events.models import ProcessEvent

            cutoff = timezone.now() - timedelta(days=30)
            deleted, _ = ProcessEvent.objects.filter(
                kind="request", started_at__lt=cutoff
            ).delete()
            if deleted:
                logger.info("Pruned %d old request events", deleted)
        except Exception:
            logger.debug("Could not prune old events", exc_info=True)
