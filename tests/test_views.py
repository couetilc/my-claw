import pytest
from django.test import Client
from django.utils import timezone

from events.models import Event, ProcessEvent


@pytest.fixture
def client():
    return Client()


@pytest.fixture
def sample_event(db):
    return Event.objects.create(
        title="Test Night",
        date="2026-06-15",
        start_time="19:00:00",
        event_url="https://example.com/test-night",
        source_hash="abc123",
        scraped_at=timezone.now(),
    )


@pytest.fixture
def sample_scrape(db):
    return ProcessEvent.objects.create(
        started_at=timezone.now(),
        finished_at=timezone.now(),
        duration_ms=200,
        pid=1,
        kind="scrape",
        status="success",
        tags={"target": "spotspotspot.com", "found": 10, "created": 5, "updated": 2, "unchanged": 3},
    )


@pytest.fixture
def sample_process(db):
    return ProcessEvent.objects.create(
        started_at=timezone.now(),
        pid=1,
        kind="process",
        status="success",
        tags={"mode": "web", "init_ms": 50, "cold_start_ms": 120},
    )


@pytest.mark.django_db
class TestEventListView:
    def test_returns_200(self, client, sample_event):
        resp = client.get("/")
        assert resp.status_code == 200

    def test_contains_event_title(self, client, sample_event):
        resp = client.get("/")
        assert b"Test Night" in resp.content

    def test_empty_list(self, client):
        resp = client.get("/")
        assert resp.status_code == 200
        assert b"No events yet" in resp.content


@pytest.mark.django_db
class TestEventDetailView:
    def test_returns_200(self, client, sample_event):
        resp = client.get(f"/events/{sample_event.slug}/")
        assert resp.status_code == 200

    def test_contains_event_title(self, client, sample_event):
        resp = client.get(f"/events/{sample_event.slug}/")
        assert b"Test Night" in resp.content

    def test_404_for_missing_slug(self, client):
        resp = client.get("/events/nonexistent-slug/")
        assert resp.status_code == 404


@pytest.mark.django_db
class TestScrapeStatsView:
    def test_returns_200(self, client, sample_scrape, sample_process):
        resp = client.get("/stats/")
        assert resp.status_code == 200

    def test_shows_scrape_data(self, client, sample_scrape):
        resp = client.get("/stats/")
        assert b"200ms" in resp.content

    def test_empty_stats(self, client):
        resp = client.get("/stats/")
        assert resp.status_code == 200
