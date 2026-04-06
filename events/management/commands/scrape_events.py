import os
import time

from django.core.management.base import BaseCommand
from django.utils import timezone

from events.models import ProcessEvent
from events.scraper import scrape
from my_claw import _startup


class Command(BaseCommand):
    help = "Scrape events from Spot Tavern and upsert into the database."

    def handle(self, **options):
        start = time.monotonic()
        now = timezone.now()

        # Find the parent process event (created in AppConfig.ready)
        parent_pk = _startup.process_event_pk
        parent = ProcessEvent.objects.filter(pk=parent_pk).first() if parent_pk else None

        pe = ProcessEvent(
            started_at=now,
            pid=os.getpid(),
            parent=parent,
            kind="scrape",
            status="running",
            tags={"target": "spotspotspot.com"},
        )
        pe._start_monotonic = start
        pe.save()

        try:
            stats = scrape()
            pe.finish(status="success", **stats)
            self.stdout.write(
                self.style.SUCCESS(
                    f"Scraped {stats['found']} events: "
                    f"{stats['created']} created, {stats['updated']} updated, "
                    f"{stats['unchanged']} unchanged "
                    f"({pe.duration_ms}ms)"
                )
            )
        except Exception as e:
            pe.finish(status="error", error_message=str(e))
            raise
