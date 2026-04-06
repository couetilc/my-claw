from datetime import timedelta

from django.db.models import Avg, Count, Q
from django.shortcuts import get_object_or_404, render
from django.utils import timezone

from events.models import Event, ProcessEvent


def event_list(request):
    events = Event.objects.all()
    return render(request, "events/list.html", {"events": events})


def event_detail(request, slug):
    event = get_object_or_404(Event, slug=slug)
    return render(request, "events/detail.html", {"event": event})


def scrape_stats(request):
    now = timezone.now()
    last_7d = now - timedelta(days=7)

    recent_scrapes = ProcessEvent.objects.filter(kind="scrape").order_by("-started_at")[:20]

    scrape_agg = ProcessEvent.objects.filter(
        kind="scrape", status="success", started_at__gte=last_7d
    ).aggregate(
        avg_duration=Avg("duration_ms"),
        total=Count("id"),
    )

    recent_requests = ProcessEvent.objects.filter(
        kind="request", started_at__gte=last_7d
    )
    request_agg = recent_requests.aggregate(
        avg_duration=Avg("duration_ms"),
        total=Count("id"),
        errors=Count("id", filter=Q(status="error")),
    )

    recent_processes = ProcessEvent.objects.filter(kind="process").order_by("-started_at")[:10]

    return render(request, "events/stats.html", {
        "recent_scrapes": recent_scrapes,
        "scrape_avg_ms": scrape_agg["avg_duration"],
        "scrape_count_7d": scrape_agg["total"],
        "request_avg_ms": request_agg["avg_duration"],
        "request_count_7d": request_agg["total"],
        "request_errors_7d": request_agg["errors"],
        "recent_processes": recent_processes,
    })
