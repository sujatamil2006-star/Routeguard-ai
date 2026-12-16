"""End-to-end weather-aware route analysis orchestrator."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from routing.services.checkpoint_generator import generate_checkpoints, haversine_miles
from routing.services.geocoding import geocode_location
from routing.services.recommendation import recommend_routes
from routing.services.risk_engine import evaluate_checkpoint_risk
from routing.services.route_provider import fetch_route_alternatives
from routing.services.weather_provider import (
    WEATHER_LIMITATIONS_NOTE,
    build_forecast_48h_timeline,
    extract_weather_at_time,
    fetch_hourly_forecasts,
    lookup_checkpoint_forecast,
)

logger = logging.getLogger("routing")

FORECAST_WINDOW_HOURS: int = 48


def analyze_trip(
    *,
    origin: str,
    destination: str,
    departure_time: datetime,
    load_weight_lb: float,
    checkpoint_interval: int = 25,
) -> dict[str, Any]:
    """Run geocoding, routing, checkpointing, weather lookup, risk scoring, and ranking."""
    utc_departure = (
        departure_time.replace(tzinfo=timezone.utc)
        if departure_time.tzinfo is None
        else departure_time.astimezone(timezone.utc)
    )

    origin_loc = geocode_location(origin)
    dest_loc = geocode_location(destination)

    straight_line_miles = haversine_miles(
        origin_loc["lat"],
        origin_loc["lon"],
        dest_loc["lat"],
        dest_loc["lon"],
    )
    if straight_line_miles < 0.1:
        raise ValueError("Origin and destination resolve to virtually the same location.")

    routing_result = fetch_route_alternatives(origin_loc, dest_loc, max_alternatives=3)
    raw_routes = routing_result["routes"]

    routes_with_checkpoints: list[dict[str, Any]] = []
    all_checkpoint_coords: list[tuple[float, float]] = []

    for route in raw_routes:
        checkpoints = generate_checkpoints(
            coordinates=route["coordinates"],
            total_duration_seconds=route["duration_seconds"],
            departure_time=utc_departure,
            interval_miles=checkpoint_interval,
            total_distance_miles=route.get("distance_miles_exact", route["distance_miles"]),
        )
        for cp in checkpoints:
            all_checkpoint_coords.append((cp["lat"], cp["lon"]))
        routes_with_checkpoints.append((route, checkpoints))

    forecasts_by_coord = fetch_hourly_forecasts(all_checkpoint_coords)

    enriched_routes: list[dict[str, Any]] = []
    for route, raw_checkpoints in routes_with_checkpoints:
        evaluated_checkpoints: list[dict[str, Any]] = []
        for cp in raw_checkpoints:
            forecast = lookup_checkpoint_forecast(forecasts_by_coord, cp["lat"], cp["lon"])
            arrival_weather = extract_weather_at_time(forecast, cp["eta"])
            arrival_risk = evaluate_checkpoint_risk(arrival_weather, load_weight_lb)
            forecast_48h = build_forecast_48h_timeline(
                forecast,
                utc_departure,
                load_weight_lb,
                hours=FORECAST_WINDOW_HOURS,
            )

            evaluated_checkpoints.append(
                {
                    "index": cp["index"],
                    "mile_marker": cp["mile_marker"],
                    "segment_miles": cp["segment_miles"],
                    "lat": cp["lat"],
                    "lon": cp["lon"],
                    "eta": cp["eta_iso"],
                    "elapsed_seconds": cp["elapsed_seconds"],
                    "elapsed_hours": cp["elapsed_hours"],
                    "is_origin": cp["is_origin"],
                    "is_destination": cp["is_destination"],
                    "weather": arrival_weather
                    or {
                        "timestamp": None,
                        "wind_mph": None,
                        "rain_in_hr": None,
                        "snow_in_hr": None,
                        "temp_f": None,
                        "weather_code": None,
                    },
                    "wind_risk": arrival_risk["wind_risk"],
                    "rain_risk": arrival_risk["rain_risk"],
                    "snow_risk": arrival_risk["snow_risk"],
                    "overall_risk": arrival_risk["overall_risk"],
                    "risk_score": arrival_risk["risk_score"],
                    "load_rule_applied": arrival_risk["load_rule_applied"],
                    "weather_missing": arrival_risk["weather_missing"],
                    "missing_fields": arrival_risk["missing_fields"],
                    "forecast_48h": forecast_48h,
                }
            )

        enriched_routes.append(
            {
                "route_id": route["route_id"],
                "name": route["name"],
                "corridor_label": route.get("corridor_label", ""),
                "distance_miles": route["distance_miles"],
                "duration_seconds": route["duration_seconds"],
                "coordinates": route["coordinates"],
                "bbox": route.get("bbox"),
                "checkpoints": evaluated_checkpoints,
            }
        )

    recommendation = recommend_routes(enriched_routes)

    forecast_timestamps = [
        (utc_departure + timedelta(hours=h)).strftime("%Y-%m-%dT%H:00Z")
        for h in range(FORECAST_WINDOW_HOURS + 1)
    ]

    logger.info(
        "Completed analysis %s -> %s: %d route(s), recommended=%s (%s)",
        origin_loc["display_name"],
        dest_loc["display_name"],
        len(recommendation["ranked_routes"]),
        recommendation["recommended_route_id"],
        recommendation["decision_criterion"],
    )

    return {
        "trip": {
            "origin": origin_loc,
            "destination": dest_loc,
            "departure_time": utc_departure.isoformat(),
            "load_weight_lb": load_weight_lb,
            "checkpoint_interval_miles": checkpoint_interval,
        },
        "recommended_route_id": recommendation["recommended_route_id"],
        "recommended_route_name": recommendation["recommended_route_name"],
        "selection_reason": recommendation["selection_reason"],
        "decision_criterion": recommendation["decision_criterion"],
        "routes": recommendation["ranked_routes"],
        "forecast_hours": list(range(FORECAST_WINDOW_HOURS + 1)),
        "forecast_timestamps": forecast_timestamps,
        "limitations": [
            routing_result["limitations_note"],
            WEATHER_LIMITATIONS_NOTE,
        ],
    }
