import hashlib
import json

from django.db import models
from django.utils.text import slugify


class Event(models.Model):
    title = models.CharField(max_length=300)
    slug = models.SlugField(max_length=350, unique=True)
    date = models.DateField()
    start_time = models.TimeField(null=True, blank=True)
    end_time = models.TimeField(null=True, blank=True)
    description = models.TextField(blank=True, default="")
    image_url = models.URLField(max_length=500, blank=True, default="")
    event_url = models.URLField(max_length=500, unique=True)
    ics_url = models.URLField(max_length=500, blank=True, default="")
    source_hash = models.CharField(max_length=64)
    scraped_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-date", "-start_time"]

    def __str__(self):
        return f"{self.title} ({self.date})"

    def save(self, **kwargs):
        if not self.slug:
            base = slugify(f"{self.title}-{self.date}")
            slug = base
            counter = 1
            while Event.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug = f"{base}-{counter}"
                counter += 1
            self.slug = slug
        super().save(**kwargs)

    @staticmethod
    def compute_hash(data: dict) -> str:
        canonical = json.dumps(data, sort_keys=True, default=str)
        return hashlib.sha256(canonical.encode()).hexdigest()


class ProcessEvent(models.Model):
    KIND_CHOICES = [
        ("process", "Process"),
        ("request", "Request"),
        ("scrape", "Scrape"),
    ]
    STATUS_CHOICES = [
        ("running", "Running"),
        ("success", "Success"),
        ("error", "Error"),
    ]

    started_at = models.DateTimeField()
    finished_at = models.DateTimeField(null=True, blank=True)
    duration_ms = models.IntegerField(null=True, blank=True)
    pid = models.IntegerField()
    parent = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.CASCADE, related_name="children"
    )
    kind = models.CharField(max_length=20, choices=KIND_CHOICES)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="running")
    tags = models.JSONField(default=dict, blank=True)
    error_message = models.TextField(blank=True, default="")

    class Meta:
        ordering = ["-started_at"]
        indexes = [
            models.Index(fields=["kind", "-started_at"]),
        ]

    def __str__(self):
        return f"{self.kind}:{self.status} pid={self.pid} @ {self.started_at}"

    def finish(self, *, status="success", error_message="", **extra_tags):
        from django.utils import timezone
        import time

        self.finished_at = timezone.now()
        if hasattr(self, "_start_monotonic"):
            self.duration_ms = int((time.monotonic() - self._start_monotonic) * 1000)
        self.status = status
        self.error_message = error_message
        if extra_tags:
            self.tags = {**self.tags, **extra_tags}
        self.save()
