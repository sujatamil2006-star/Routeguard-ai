"""Database models for storing route weather risk analyses."""

from django.db import models


class TripAnalysis(models.Model):
    """Persisted weather-aware truck route analysis result."""

    origin_query = models.CharField(max_length=255)
    destination_query = models.CharField(max_length=255)
    origin_display_name = models.CharField(max_length=255, blank=True)
    destination_display_name = models.CharField(max_length=255, blank=True)
    origin_lat = models.FloatField()
    origin_lon = models.FloatField()
    destination_lat = models.FloatField()
    destination_lon = models.FloatField()
    departure_time = models.DateTimeField()
    load_weight_lb = models.FloatField()
    checkpoint_interval_miles = models.PositiveSmallIntegerField()
    recommended_route_id = models.CharField(max_length=64)
    selection_reason = models.TextField()
    result_payload = models.JSONField()
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name_plural = "Trip analyses"

    def __str__(self) -> str:
        return (
            f"TripAnalysis #{self.pk}: "
            f"{self.origin_query} -> {self.destination_query} "
            f"({self.recommended_route_id})"
        )
