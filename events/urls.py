from django.urls import path

from events import views

urlpatterns = [
    path("", views.event_list, name="event-list"),
    path("events/<slug:slug>/", views.event_detail, name="event-detail"),
    path("stats/", views.scrape_stats, name="scrape-stats"),
]
