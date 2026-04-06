"""Scraper for Spot Tavern events via Squarespace JSON API."""

import hashlib
import json
import logging
from datetime import datetime, date, time
from zoneinfo import ZoneInfo

import httpx
from bs4 import BeautifulSoup
from django.utils import timezone

logger = logging.getLogger(__name__)

BASE_URL = "https://www.spotspotspot.com"
EVENTS_JSON_URL = f"{BASE_URL}/events?format=json"
VENUE_TZ = ZoneInfo("America/Indiana/Indianapolis")


def fetch_events_json() -> list[dict]:
    """Fetch the first page of events from the JSON API (~30 events)."""
    resp = httpx.get(EVENTS_JSON_URL, timeout=30, follow_redirects=True)
    resp.raise_for_status()
    data = resp.json()
    # Events live in 'upcoming' and 'past' arrays at the top level
    events = list(data.get("upcoming", [])) + list(data.get("past", []))
    return events


def parse_event(raw: dict) -> dict:
    """Transform a Squarespace JSON event into fields matching our Event model."""
    # Dates: millisecond epoch → Python date/time
    start_ms = raw.get("startDate")
    end_ms = raw.get("endDate")

    # Convert epoch → UTC → venue local time, then extract date/time
    start_utc = datetime.fromtimestamp(start_ms // 1000, tz=timezone.UTC) if start_ms else None
    end_utc = datetime.fromtimestamp(end_ms // 1000, tz=timezone.UTC) if end_ms else None

    start_local = start_utc.astimezone(VENUE_TZ) if start_utc else None
    end_local = end_utc.astimezone(VENUE_TZ) if end_utc else None

    event_date = start_local.date() if start_local else date.today()
    start_time = start_local.time().replace(microsecond=0) if start_local else None
    end_time = end_local.time().replace(microsecond=0) if end_local else None

    # Body HTML → plain text
    body_html = raw.get("body", "")
    description = ""
    if body_html:
        soup = BeautifulSoup(body_html, "html.parser")
        description = soup.get_text(separator="\n", strip=True)

    # URLs
    full_url = raw.get("fullUrl", "")
    event_url = f"{BASE_URL}{full_url}" if full_url else ""
    ics_url = f"{event_url}?format=ical" if event_url else ""

    return {
        "title": raw.get("title", ""),
        "date": event_date,
        "start_time": start_time,
        "end_time": end_time,
        "description": description,
        "image_url": raw.get("assetUrl", ""),
        "event_url": event_url,
        "ics_url": ics_url,
    }


def compute_hash(event_dict: dict) -> str:
    """SHA-256 of the event content for change detection."""
    hashable = {k: v for k, v in event_dict.items() if k not in ("scraped_at",)}
    canonical = json.dumps(hashable, sort_keys=True, default=str)
    return hashlib.sha256(canonical.encode()).hexdigest()


def upsert_events(parsed_events: list[dict]) -> dict:
    """Upsert events into the database. Returns stats dict."""
    from events.models import Event

    stats = {"found": len(parsed_events), "created": 0, "updated": 0, "unchanged": 0}
    now = timezone.now()

    for event_data in parsed_events:
        source_hash = compute_hash(event_data)
        event_url = event_data["event_url"]

        if not event_url:
            continue

        try:
            existing = Event.objects.get(event_url=event_url)
            if existing.source_hash == source_hash:
                stats["unchanged"] += 1
            else:
                for key, value in event_data.items():
                    setattr(existing, key, value)
                existing.source_hash = source_hash
                existing.scraped_at = now
                existing.save()
                stats["updated"] += 1
        except Event.DoesNotExist:
            Event.objects.create(
                **event_data,
                source_hash=source_hash,
                scraped_at=now,
            )
            stats["created"] += 1

    return stats


def scrape() -> dict:
    """Full scrape pipeline: fetch → parse → upsert. Returns stats."""
    raw_events = fetch_events_json()
    parsed = [parse_event(raw) for raw in raw_events]
    return upsert_events(parsed)
