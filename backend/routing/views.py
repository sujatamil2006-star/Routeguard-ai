"""REST API views for RouteGuard AI."""

from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from routing.models import TripAnalysis
from routing.serializers import AnalyzeRouteRequestSerializer
from routing.services.analyzer import analyze_trip
from routing.services.http_client import ExternalServiceError


@api_view(["GET"])
def health_check(request):
    return Response(
        {
            "status": "success",
            "message": "RouteGuard AI backend is running!",
            "application": "RouteGuard AI",
            "version": "1.0.0",
        },
        status=status.HTTP_200_OK,
    )


@api_view(["GET"])
def app_config(request):
    return Response(
        {
            "checkpoint_intervals": [10, 25, 50],
            "weather_forecast_hours": 48,
            "risk_levels": [
                "Low",
                "Moderate",
                "High",
                "Severe",
                "No Travel",
            ],
        },
        status=status.HTTP_200_OK,
    )


@api_view(["POST"])
def analyze_routes(request):
    """Validate trip input, run weather-aware route analysis, and persist the result."""
    serializer = AnalyzeRouteRequestSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(
            {
                "status": "error",
                "message": "Invalid route analysis parameters.",
                "errors": serializer.errors,
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    validated = serializer.validated_data
    try:
        analysis_payload = analyze_trip(
            origin=validated["origin"],
            destination=validated["destination"],
            departure_time=validated["departure_time"],
            load_weight_lb=validated["load_weight_lb"],
            checkpoint_interval=validated["checkpoint_interval"],
        )
    except ValueError as exc:
        return Response(
            {
                "status": "error",
                "code": "invalid_trip_input",
                "message": str(exc),
            },
            status=status.HTTP_400_BAD_REQUEST,
        )
    except ExternalServiceError as exc:
        return Response(
            {
                "status": "error",
                "code": exc.code,
                "message": exc.message,
            },
            status=exc.status_code,
        )

    origin_loc = analysis_payload["trip"]["origin"]
    dest_loc = analysis_payload["trip"]["destination"]

    record = TripAnalysis.objects.create(
        origin_query=validated["origin"],
        destination_query=validated["destination"],
        origin_display_name=origin_loc.get("display_name", ""),
        destination_display_name=dest_loc.get("display_name", ""),
        origin_lat=origin_loc["lat"],
        origin_lon=origin_loc["lon"],
        destination_lat=dest_loc["lat"],
        destination_lon=dest_loc["lon"],
        departure_time=validated["departure_time"],
        load_weight_lb=validated["load_weight_lb"],
        checkpoint_interval_miles=validated["checkpoint_interval"],
        recommended_route_id=analysis_payload["recommended_route_id"],
        selection_reason=analysis_payload["selection_reason"],
        result_payload=analysis_payload,
    )

    response_data = {
        "analysis_id": record.pk,
        "created_at": record.created_at.isoformat(),
        **analysis_payload,
    }
    record.result_payload = response_data
    record.save(update_fields=["result_payload"])

    return Response(response_data, status=status.HTTP_200_OK)


@api_view(["GET"])
def get_analysis(request, analysis_id: int):
    """Retrieve a previously saved route analysis by ID."""
    record = TripAnalysis.objects.filter(pk=analysis_id).first()
    if record is None:
        return Response(
            {
                "status": "error",
                "code": "not_found",
                "message": f"Analysis {analysis_id} was not found.",
            },
            status=status.HTTP_404_NOT_FOUND,
        )

    payload = dict(record.result_payload)
    payload.setdefault("analysis_id", record.pk)
    payload.setdefault("created_at", record.created_at.isoformat())
    return Response(payload, status=status.HTTP_200_OK)
