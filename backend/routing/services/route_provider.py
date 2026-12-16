"""GraphHopper routing provider for generating alternative routes."""

from __future__ import annotations

import hashlib
import logging
from typing import Any

from django.conf import settings
from django.core.cache import cache

from routing.services.http_client import (
    ExternalServiceConfigError,
    RouteNotFoundError,
    request_json,
)

logger = logging.getLogger("routing")

METERS_PER_MILE: float = 1609.344
ROUTE_CACHE_TTL_SECONDS: int = 1800  # 30 minutes
DEFAULT_MAX_ALTERNATIVES: int = 3
ROUTE_LIMITATIONS_NOTE: str = (
    "Routes are generated using GraphHopper's standard road profile ('car') and "
    "do not enforce commercial truck height, bridge weight, or hazmat legal restrictions."
)


def _decode_polyline(encoded: str, is_3d: bool = False) -> list[list[float]]:
    """Decode an encoded polyline string into GeoJSON [lon, lat] coordinates."""
    coordinates: list[list[float]] = []
    index = 0
    lat = 0
    lon = 0
    elev = 0
    length = len(encoded)

    while index < length:
        for axis in range(3 if is_3d else 2):
            shift = 0
            result = 0
            while True:
                b = ord(encoded[index]) - 63
                index += 1
                result |= (b & 0x1F) << shift
                shift += 5
                if b < 0x20:
                    break
            delta = ~(result >> 1) if (result & 1) else (result >> 1)
            if axis == 0:
                lat += delta
            elif axis == 1:
                lon += delta
            else:
                elev += delta
        coordinates.append([round(lon * 1e-5, 6), round(lat * 1e-5, 6)])
    return coordinates


def _extract_coordinates(path: dict[str, Any]) -> list[list[float]]:
    """Extract GeoJSON [lon, lat] coordinates from a GraphHopper path entry."""
    points = path.get("points")
    if isinstance(points, dict):
        raw_coords = points.get("coordinates") or []
        return [[float(pt[0]), float(pt[1])] for pt in raw_coords if len(pt) >= 2]
    if isinstance(points, str) and points:
        return _decode_polyline(points, is_3d=bool(path.get("points_encoded_3d")))
    return []


def _compute_bbox(coordinates: list[list[float]]) -> list[float] | None:
    """Compute [min_lon, min_lat, max_lon, max_lat] bounding box from coordinates."""
    if not coordinates:
        return None
    lons = [pt[0] for pt in coordinates]
    lats = [pt[1] for pt in coordinates]
    return [min(lons), min(lats), max(lons), max(lats)]


def _normalize_path(path: dict[str, Any], index: int) -> dict[str, Any] | None:
    """Convert a raw GraphHopper path object into our internal route structure."""
    coords = _extract_coordinates(path)
    if len(coords) < 2:
        return None

    distance_meters = float(path.get("distance") or 0.0)
    time_ms = float(path.get("time") or 0.0)
    distance_miles = round(distance_meters / METERS_PER_MILE, 2)
    duration_seconds = round(time_ms / 1000.0, 2)

    description = path.get("description")
    corridor_label = ""
    if isinstance(description, list) and description:
        corridor_label = ", ".join(str(d) for d in description[:2] if d)
    elif isinstance(description, str) and description.strip():
        corridor_label = description.strip()

    bbox = path.get("bbox")
    if not isinstance(bbox, list) or len(bbox) < 4:
        bbox = _compute_bbox(coords)

    return {
        "route_id": f"route_{index}",
        "name": f"Route {index}" + (f" ({corridor_label})" if corridor_label else ""),
        "corridor_label": corridor_label,
        "distance_miles": distance_miles,
        "distance_miles_exact": distance_meters / METERS_PER_MILE,
        "duration_seconds": duration_seconds,
        "coordinates": coords,
        "bbox": bbox,
    }


def _path_signature(path: dict[str, Any]) -> tuple[float, float, int]:
    """Deduplicate identical paths returned across relaxed alternative queries."""
    coords = _extract_coordinates(path)
    return (
        round(float(path.get("distance") or 0.0), -1),
        round(float(path.get("time") or 0.0), -2),
        len(coords),
    )


def _query_graphhopper_routes(
    origin_lon: float,
    origin_lat: float,
    dest_lon: float,
    dest_lat: float,
    profile: str,
    api_key: str,
    base_url: str,
    max_paths: int,
    max_weight_factor: float,
    max_share_factor: float,
) -> list[dict[str, Any]]:
    """Invoke GraphHopper Routing API with alternative_route algorithm."""
    payload = {
        "points": [[origin_lon, origin_lat], [dest_lon, dest_lat]],
        "profile": profile,
        "points_encoded": False,
        "instructions": False,
        "calc_points": True,
        "algorithm": "alternative_route",
        "alternative_route.max_paths": max_paths,
        "alternative_route.max_weight_factor": max_weight_factor,
        "alternative_route.max_share_factor": max_share_factor,
    }
    data = request_json(
        "POST",
        f"{base_url}/route",
        params={"key": api_key},
        json_body=payload,
        service_name="GraphHopper Routing",
    )
    paths = data.get("paths") if isinstance(data, dict) else None
    return paths if isinstance(paths, list) else []


def fetch_route_alternatives(
    origin: dict[str, Any],
    destination: dict[str, Any],
    *,
    max_alternatives: int = DEFAULT_MAX_ALTERNATIVES,
) -> dict[str, Any]:
    """Fetch up to 3 genuine alternative routes between origin and destination."""
    try:
        origin_lat = float(origin["lat"])
        origin_lon = float(origin["lon"])
        dest_lat = float(destination["lat"])
        dest_lon = float(destination["lon"])
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("Origin and destination must include numeric lat and lon.") from exc

    profile = getattr(settings, "GRAPHHOPPER_ROUTE_PROFILE", "car")
    coord_sig = (
        f"{profile}:{origin_lat:.5f},{origin_lon:.5f}:"
        f"{dest_lat:.5f},{dest_lon:.5f}:{max_alternatives}"
    )
    cache_key = f"routes:{hashlib.sha256(coord_sig.encode('utf-8')).hexdigest()}"
    cached = cache.get(cache_key)
    if cached is not None:
        logger.debug("Route cache hit for %s", coord_sig)
        return cached

    api_key = getattr(settings, "GRAPHHOPPER_API_KEY", "")
    if not api_key:
        raise ExternalServiceConfigError(
            "GRAPHHOPPER_API_KEY is not configured on the backend."
        )

    base_url = getattr(settings, "GRAPHHOPPER_BASE_URL", "https://graphhopper.com/api/1")

    raw_paths = _query_graphhopper_routes(
        origin_lon=origin_lon,
        origin_lat=origin_lat,
        dest_lon=dest_lon,
        dest_lat=dest_lat,
        profile=profile,
        api_key=api_key,
        base_url=base_url,
        max_paths=max_alternatives,
        max_weight_factor=1.6,
        max_share_factor=0.7,
    )

    # If the strict alternative thresholds returned fewer than 3 alternatives,
    # query once with relaxed share/weight thresholds to uncover additional corridors.
    if 0 < len(raw_paths) < max_alternatives:
        relaxed_paths = _query_graphhopper_routes(
            origin_lon=origin_lon,
            origin_lat=origin_lat,
            dest_lon=dest_lon,
            dest_lat=dest_lat,
            profile=profile,
            api_key=api_key,
            base_url=base_url,
            max_paths=max_alternatives,
            max_weight_factor=2.2,
            max_share_factor=0.9,
        )
        seen_sigs = {_path_signature(p) for p in raw_paths}
        for candidate in relaxed_paths:
            sig = _path_signature(candidate)
            if sig not in seen_sigs:
                raw_paths.append(candidate)
                seen_sigs.add(sig)
            if len(raw_paths) >= max_alternatives:
                break

    if not raw_paths:
        raise RouteNotFoundError(
            "No drivable routes were found between the specified origin and destination."
        )

    normalized_routes: list[dict[str, Any]] = []
    for path in raw_paths[:max_alternatives]:
        normalized = _normalize_path(path, len(normalized_routes) + 1)
        if normalized is not None:
            normalized_routes.append(normalized)

    if not normalized_routes:
        raise RouteNotFoundError(
            "Routing response did not include valid route geometry."
        )

    result = {
        "routes": normalized_routes,
        "provider": "graphhopper",
        "profile": profile,
        "route_count": len(normalized_routes),
        "limitations_note": ROUTE_LIMITATIONS_NOTE,
    }
    cache.set(cache_key, result, timeout=ROUTE_CACHE_TTL_SECONDS)
    logger.info(
        "Fetched %d route alternative(s) from GraphHopper (%s -> %s)",
        len(normalized_routes),
        f"{origin_lat:.4f},{origin_lon:.4f}",
        f"{dest_lat:.4f},{dest_lon:.4f}",
    )
    return result
