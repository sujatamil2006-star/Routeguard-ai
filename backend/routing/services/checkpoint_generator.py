"""Route checkpoint generation and arrival time interpolation service."""

from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone
from typing import Any, Sequence

EARTH_RADIUS_MILES: float = 3958.7613
ALLOWED_CHECKPOINT_INTERVALS: tuple[int, ...] = (10, 25, 50)
DESTINATION_SNAP_TOLERANCE_MILES: float = 0.01


def haversine_miles(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute great-circle distance in miles between two (lat, lon) points."""
    lat1_rad = math.radians(lat1)
    lat2_rad = math.radians(lat2)
    dlat = lat2_rad - lat1_rad
    dlon = math.radians(lon2 - lon1)

    a = (
        math.sin(dlat / 2.0) ** 2
        + math.cos(lat1_rad) * math.cos(lat2_rad) * math.sin(dlon / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))
    return EARTH_RADIUS_MILES * c


def _validate_coordinates(coordinates: Sequence[Sequence[float]]) -> list[tuple[float, float]]:
    """Validate and normalize [lon, lat] coordinates."""
    if not coordinates or len(coordinates) < 2:
        raise ValueError("Route must contain at least two [lon, lat] coordinates.")

    normalized: list[tuple[float, float]] = []
    for idx, point in enumerate(coordinates):
        if not isinstance(point, (list, tuple)) or len(point) < 2:
            raise ValueError(f"Coordinate at index {idx} must be [lon, lat].")
        lon, lat = point[0], point[1]
        if isinstance(lon, bool) or isinstance(lat, bool):
            raise ValueError(f"Coordinate at index {idx} cannot contain booleans.")
        try:
            lon_f = float(lon)
            lat_f = float(lat)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Coordinate at index {idx} must be numeric.") from exc
        if math.isnan(lon_f) or math.isnan(lat_f) or math.isinf(lon_f) or math.isinf(lat_f):
            raise ValueError(f"Coordinate at index {idx} must be finite.")
        if not (-180.0 <= lon_f <= 180.0) or not (-90.0 <= lat_f <= 90.0):
            raise ValueError(f"Coordinate at index {idx} is out of valid lon/lat bounds.")
        normalized.append((lon_f, lat_f))
    return normalized


def _normalize_departure_time(departure_time: datetime) -> datetime:
    """Ensure departure_time is a timezone-aware datetime (defaulting naive to UTC)."""
    if not isinstance(departure_time, datetime):
        raise ValueError("departure_time must be a datetime instance.")
    if departure_time.tzinfo is None:
        return departure_time.replace(tzinfo=timezone.utc)
    return departure_time


def _build_cumulative_distances(points: list[tuple[float, float]]) -> list[float]:
    """Compute cumulative Haversine miles along polyline vertices."""
    cumulative = [0.0]
    for i in range(1, len(points)):
        lon1, lat1 = points[i - 1]
        lon2, lat2 = points[i]
        cumulative.append(cumulative[-1] + haversine_miles(lat1, lon1, lat2, lon2))
    return cumulative


def _interpolate_point_at_distance(
    points: list[tuple[float, float]],
    cumulative_miles: list[float],
    target_mile: float,
) -> tuple[float, float]:
    """Interpolate (lon, lat) along the polyline at a given cumulative mile distance."""
    total_miles = cumulative_miles[-1]
    if target_mile <= 0.0 or total_miles <= 0.0:
        return points[0]
    if target_mile >= total_miles:
        return points[-1]

    for i in range(1, len(cumulative_miles)):
        d_prev = cumulative_miles[i - 1]
        d_curr = cumulative_miles[i]
        if target_mile <= d_curr:
            seg_len = d_curr - d_prev
            if seg_len <= 0.0:
                return points[i]
            ratio = (target_mile - d_prev) / seg_len
            lon1, lat1 = points[i - 1]
            lon2, lat2 = points[i]
            return (
                lon1 + (lon2 - lon1) * ratio,
                lat1 + (lat2 - lat1) * ratio,
            )
    return points[-1]


def _build_mile_markers(total_distance_miles: float, interval_miles: int) -> list[float]:
    """Build ordered mile markers from 0 to total_distance_miles at interval_miles."""
    if total_distance_miles <= DESTINATION_SNAP_TOLERANCE_MILES:
        return [0.0]

    markers = [0.0]
    next_mile = float(interval_miles)
    while next_mile < total_distance_miles - DESTINATION_SNAP_TOLERANCE_MILES:
        markers.append(round(next_mile, 4))
        next_mile += interval_miles

    markers.append(round(total_distance_miles, 4))
    return markers


def _compute_segment_weights(markers: list[float], total_distance_miles: float) -> list[float]:
    """Assign each checkpoint the exact distance (miles) of the corridor nearest to it.

    Uses midpoint (Voronoi) partitioning so every checkpoint—including origin and
    destination—represents a contiguous stretch and sum(weights) == total_distance_miles.
    """
    n = len(markers)
    if n == 0:
        return []
    if n == 1:
        return [round(total_distance_miles, 6)]

    # Use exact total_distance_miles as final endpoint to eliminate rounding drift.
    exact_positions = list(markers[:-1]) + [total_distance_miles]
    weights: list[float] = []
    for i in range(n):
        if i == 0:
            weights.append((exact_positions[1] - exact_positions[0]) / 2.0)
        elif i == n - 1:
            weights.append((exact_positions[n - 1] - exact_positions[n - 2]) / 2.0)
        else:
            weights.append((exact_positions[i + 1] - exact_positions[i - 1]) / 2.0)
    return [round(w, 6) for w in weights]


def generate_checkpoints(
    coordinates: Sequence[Sequence[float]],
    total_duration_seconds: float,
    departure_time: datetime,
    interval_miles: int = 25,
    total_distance_miles: float | None = None,
    allowed_intervals: Sequence[int] = ALLOWED_CHECKPOINT_INTERVALS,
) -> list[dict[str, Any]]:
    """Generate evenly spaced weather checkpoints and ETAs along a route polyline.

    Args:
        coordinates: Sequence of [lon, lat] points (GeoJSON order).
        total_duration_seconds: Total route travel time in seconds (>= 0).
        departure_time: Trip departure datetime (naive values treated as UTC).
        interval_miles: Checkpoint spacing in miles (10, 25, or 50).
        total_distance_miles: Authoritative route distance in miles, if available.
            When omitted, derived from geodesic polyline length.
        allowed_intervals: Permitted checkpoint intervals.

    Returns:
        Ordered list of checkpoint dicts with lat, lon, mile_marker,
        segment_miles, eta, eta_iso, elapsed_seconds, elapsed_hours,
        is_origin, and is_destination.
    """
    if isinstance(interval_miles, bool) or not isinstance(interval_miles, int):
        raise ValueError("interval_miles must be an integer.")
    if interval_miles not in allowed_intervals:
        raise ValueError(
            f"interval_miles must be one of {tuple(allowed_intervals)}, got {interval_miles}."
        )

    if isinstance(total_duration_seconds, bool):
        raise ValueError("total_duration_seconds must be numeric.")
    try:
        duration_sec = float(total_duration_seconds)
    except (TypeError, ValueError) as exc:
        raise ValueError("total_duration_seconds must be a valid number.") from exc
    if math.isnan(duration_sec) or math.isinf(duration_sec) or duration_sec < 0:
        raise ValueError("total_duration_seconds must be a non-negative finite number.")

    dep_dt = _normalize_departure_time(departure_time)
    points = _validate_coordinates(coordinates)
    polyline_cumulative = _build_cumulative_distances(points)
    polyline_miles = polyline_cumulative[-1]

    if total_distance_miles is not None:
        if isinstance(total_distance_miles, bool):
            raise ValueError("total_distance_miles must be numeric.")
        try:
            route_miles = float(total_distance_miles)
        except (TypeError, ValueError) as exc:
            raise ValueError("total_distance_miles must be a valid number.") from exc
        if math.isnan(route_miles) or math.isinf(route_miles) or route_miles < 0:
            raise ValueError("total_distance_miles must be a non-negative finite number.")
    else:
        route_miles = polyline_miles

    markers = _build_mile_markers(route_miles, interval_miles)
    segment_weights = _compute_segment_weights(markers, route_miles)

    checkpoints: list[dict[str, Any]] = []
    last_idx = len(markers) - 1

    for idx, marker in enumerate(markers):
        if route_miles > 0.0 and polyline_miles > 0.0:
            fraction = min(1.0, max(0.0, marker / route_miles))
            polyline_target = fraction * polyline_miles
            lon, lat = _interpolate_point_at_distance(points, polyline_cumulative, polyline_target)
            elapsed_seconds = duration_sec * fraction
        else:
            lon, lat = points[0] if idx == 0 else points[-1]
            elapsed_seconds = 0.0 if idx == 0 else duration_sec

        eta = dep_dt + timedelta(seconds=elapsed_seconds)
        checkpoints.append(
            {
                "index": idx,
                "mile_marker": round(marker, 2),
                "segment_miles": segment_weights[idx],
                "lat": round(lat, 6),
                "lon": round(lon, 6),
                "eta": eta,
                "eta_iso": eta.isoformat(),
                "elapsed_seconds": round(elapsed_seconds, 2),
                "elapsed_hours": round(elapsed_seconds / 3600.0, 4),
                "is_origin": idx == 0,
                "is_destination": idx == last_idx,
            }
        )

    return checkpoints
