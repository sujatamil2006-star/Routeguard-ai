"""DRF serializers for RouteGuard AI API request validation."""

from datetime import timezone

from rest_framework import serializers


class AnalyzeRouteRequestSerializer(serializers.Serializer):
    """Validate incoming trip parameters for weather-aware route analysis."""

    origin = serializers.CharField(
        max_length=255,
        allow_blank=False,
        trim_whitespace=True,
    )
    destination = serializers.CharField(
        max_length=255,
        allow_blank=False,
        trim_whitespace=True,
    )
    departure_time = serializers.DateTimeField()
    load_weight_lb = serializers.FloatField(min_value=0.0, max_value=200000.0)
    checkpoint_interval = serializers.ChoiceField(
        choices=[10, 25, 50],
        default=25,
    )

    def validate_checkpoint_interval(self, value):
        return int(value)

    def validate_departure_time(self, value):
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)

    def validate(self, attrs):
        origin = attrs["origin"].strip()
        destination = attrs["destination"].strip()
        if origin.lower() == destination.lower():
            raise serializers.ValidationError(
                {"destination": "Origin and destination must be different locations."}
            )
        attrs["origin"] = origin
        attrs["destination"] = destination
        return attrs
