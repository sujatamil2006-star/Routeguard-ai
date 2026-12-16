"""Admin registrations for RouteGuard AI."""

from django.contrib import admin

from .models import TripAnalysis


@admin.register(TripAnalysis)
class TripAnalysisAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "origin_query",
        "destination_query",
        "load_weight_lb",
        "checkpoint_interval_miles",
        "recommended_route_id",
        "created_at",
    )
    list_filter = ("checkpoint_interval_miles", "recommended_route_id", "created_at")
    search_fields = ("origin_query", "destination_query", "selection_reason")
    readonly_fields = ("created_at",)
