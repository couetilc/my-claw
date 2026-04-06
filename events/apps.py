import atexit
import logging
import os
import sys
import time
import warnings

from django.apps import AppConfig

logger = logging.getLogger(__name__)


class EventsConfig(AppConfig):
    name = "events"

    def ready(self):
        from my_claw import _startup

        t1_ns = time.time_ns()
        init_ms = (t1_ns - _startup.t0_ns) // 1_000_000

        mode = "web" if "uvicorn" in sys.argv[0] else "command"

        tags = {"mode": mode, "init_ms": init_ms}

        birth_ns = os.environ.get("PROCESS_BIRTH_NS")
        if birth_ns:
            try:
                tags["birth_ns"] = int(birth_ns)
            except ValueError:
                logger.warning("Invalid PROCESS_BIRTH_NS: %s", birth_ns)

        # Skip DB writes during makemigrations/migrate/etc.
        skip_commands = {"makemigrations", "migrate", "showmigrations", "sqlmigrate"}
        if any(cmd in sys.argv for cmd in skip_commands):
            return

        try:
            from django.utils import timezone
            from events.models import ProcessEvent

            with warnings.catch_warnings():
                warnings.filterwarnings("ignore", message="Accessing the database during app initialization")
                pe = ProcessEvent.objects.create(
                    started_at=timezone.now(),
                    pid=os.getpid(),
                    kind="process",
                    status="running",
                    tags=tags,
                )
            pe._start_monotonic = _startup.t0_monotonic
            _startup.process_event_pk = pe.pk

            def _on_exit():
                try:
                    pe.refresh_from_db()
                    pe.finish(status=pe.status if pe.status != "running" else "success")
                except Exception:
                    pass

            atexit.register(_on_exit)
        except Exception:
            # DB might not be migrated yet (e.g., during makemigrations)
            logger.debug("Could not create ProcessEvent — DB may not be ready", exc_info=True)
