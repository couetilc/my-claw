from django.contrib import admin

from events.models import Event, ProcessEvent


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    list_display = ["title", "date", "start_time", "created_at"]
    list_filter = ["date"]
    search_fields = ["title", "description"]
    prepopulated_fields = {"slug": ("title",)}


@admin.register(ProcessEvent)
class ProcessEventAdmin(admin.ModelAdmin):
    list_display = ["kind", "status", "pid", "started_at", "duration_ms"]
    list_filter = ["kind", "status"]
    readonly_fields = ["tags"]
