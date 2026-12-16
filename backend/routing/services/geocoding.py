"""GraphHopper geocoding service with caching and coordinate fallback parsing."""

from __future__ import annotations

import hashlib
import logging
import re
from typing import Any

from django.conf import settings
from django.core.cache import cache

from routing.services.http_client import (
    ExternalServiceConfigError,
    LocationNotFoundError,
    request_json,
)

logger = logging.getLogger("routing")

GEOCODE_CACHE_TTL_SECONDS: int = 86400  # 24 hours
_COORDINATE_PATTERN = re.compile(
    r"^\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*$"
)


def _format_display_name(hit: dict[str, Any], fallback: str) -> str:
    """Build a clean, deduplicated human-readable place name from a GraphHopper hit."""
    parts: list[str] = []
    for key in ("name", "city", "state", "country"):
        val = hit.get(key)
        if isinstance(val, str):
            cleaned = val.strip()
            if cleaned and cleaned not in parts:
                parts.append(cleaned)
    return ", ".join(parts) if parts else fallback


def _try_parse_coordinates(query: str) -> dict[str, Any] | None:
    """Parse explicit 'lat, lon' coordinate strings if within valid WGS84 bounds."""
    match = _COORDINATE_PATTERN.match(query)
    if not match:
        return None
    lat = float(match.group(1))
    lon = float(match.group(2))
    if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
        raise ValueError("Coordinate latitude must be in [-90, 90] and longitude in [-180, 180].")
    return {
        "query": query.strip(),
        "display_name": f"{lat:.4f}, {lon:.4f}",
        "lat": round(lat, 6),
        "lon": round(lon, 6),
        "country": "",
        "state": "",
        "source": "coordinates",
    }


def geocode_location(query: str) -> dict[str, Any]:
    """Resolve a place name, address, or 'lat, lon' string into coordinates."""
    if not isinstance(query, str) or not query.strip():
        raise ValueError("Location query must be a non-empty string.")

    normalized_query = " ".join(query.strip().split())

    parsed_coords = _try_parse_coordinates(normalized_query)
    if parsed_coords is not None:
        return parsed_coords

    cache_key = f"geocode:{hashlib.sha256(normalized_query.lower().encode('utf-8')).hexdigest()}"
    cached = cache.get(cache_key)
    if cached is not None:
        logger.debug("Geocode cache hit for %r", normalized_query)
        return cached

    api_key = getattr(settings, "GRAPHHOPPER_API_KEY", "")
    if not api_key:
        raise ExternalServiceConfigError(
            "GRAPHHOPPER_API_KEY is not configured on the backend."
        )

    base_url = getattr(settings, "GRAPHHOPPER_BASE_URL", "https://graphhopper.com/api/1")
    data = request_json(
        "GET",
        f"{base_url}/geocode",
        params={
            "q": normalized_query,
            "limit": 5,
            "locale": "en",
            "key": api_key,
        },
        service_name="GraphHopper Geocoding",
    )

    hits = data.get("hits") if isinstance(data, dict) else None
    if not hits:
        raise LocationNotFoundError(
            f"Could not find coordinates for location {normalized_query!r}."
        )

    selected_hit: dict[str, Any] | None = None
    for hit in hits:
        point = hit.get("point") if isinstance(hit, dict) else None
        if isinstance(point, dict) and point.get("lat") is not None and point.get("lng") is not None:
            selected_hit = hit
            break

    if selected_hit is None:
        raise LocationNotFoundError(
            f"Geocoding response for {normalized_query!r} contained no valid coordinates."
        )

    point = selected_hit["point"]
    result = {
        "query": normalized_query,
        "display_name": _format_display_name(selected_hit, normalized_query),
        "lat": round(float(point["lat"]), 6),
        "lon": round(float(point["lng"]), 6),
        "country": selected_hit.get("country", "") or "",
        "state": selected_hit.get("state", "") or "",
        "source": "graphhopper",
    }

    cache.set(cache_key, result, timeout=GEOCODE_CACHE_TTL_SECONDS)
    logger.info("Geocoded %r -> (%s, %s)", normalized_query, result["lat"], result["lon"])
    return result
