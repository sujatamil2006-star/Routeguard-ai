"""Open-Meteo hourly weather forecast provider with batching, unit normalization, and caching."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Sequence

from django.conf import settings
from django.core.cache import cache

from routing.services.http_client import ExternalServiceError, request_json
from routing.services.risk_engine import evaluate_checkpoint_risk

logger = logging.getLogger("routing")

WEATHER_CACHE_TTL_SECONDS: int = 900  # 15 minutes
MAX_BATCH_COORDINATES: int = 40
DEFAULT_FORECAST_DAYS: int = 7

WEATHER_LIMITATIONS_NOTE: str = (
    "Weather forecasts use Open-Meteo hourly gridded model data (up to 7 days) "
    "matched to each checkpoint's nearest hour."
)


def _round_coord_key(lat: float, lon: float) -> tuple[float, float]:
    """Round coordinates to 3 decimals (~110m) for cache/batch deduplication."""
    return (round(float(lat), 3), round(float(lon), 3))


def _convert_wind_to_mph(value: float | None, unit: str | None) -> float | None:
    if value is None:
        return None
    val = float(value)
    unit_norm = (unit or "mph").strip().lower()
    if unit_norm in ("mph", "mp/h"):
        return round(val, 2)
    if unit_norm in ("km/h", "kmh"):
        return round(val * 0.621371192, 2)
    if unit_norm in ("m/s", "ms"):
        return round(val * 2.23693629, 2)
    if unit_norm in ("kn", "kt", "knots"):
        return round(val * 1.15077945, 2)
    return round(val, 2)


def _convert_precip_to_inches(
    value: float | None,
    unit: str | None,
    *,
    default_metric: str = "mm",
) -> float | None:
    if value is None:
        return None
    val = float(value)
    unit_norm = (unit or default_metric).strip().lower()
    if unit_norm in ("inch", "in", "inches"):
        return round(val, 4)
    if unit_norm == "cm":
        return round(val / 2.54, 4)
    if unit_norm == "mm":
        return round(val / 25.4, 4)
    return round(val, 4)


def _convert_temp_to_f(value: float | None, unit: str | None) -> float | None:
    if value is None:
        return None
    val = float(value)
    unit_norm = (unit or "°F").strip().lower()
    if "c" in unit_norm:
        return round((val * 9.0 / 5.0) + 32.0, 1)
    return round(val, 1)


def _parse_utc_hour_key(time_str: str) -> str:
    """Normalize an Open-Meteo ISO timestamp string to 'YYYY-MM-DDTHH:00Z'."""
    dt = datetime.fromisoformat(time_str.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    else:
        dt = dt.astimezone(timezone.utc)
    dt = dt.replace(minute=0, second=0, microsecond=0)
    return dt.strftime("%Y-%m-%dT%H:00Z")


def _nearest_utc_hour_key(dt: datetime) -> str:
    """Round a datetime to the nearest UTC hour key."""
    utc_dt = dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)
    floored = utc_dt.replace(minute=0, second=0, microsecond=0)
    if utc_dt.minute >= 30:
        floored = floored + timedelta(hours=1)
    return floored.strftime("%Y-%m-%dT%H:00Z")


def _normalize_location_forecast(raw: dict[str, Any]) -> dict[str, Any]:
    """Normalize one Open-Meteo location forecast payload into an hourly index."""
    hourly = raw.get("hourly") or {}
    units = raw.get("hourly_units") or {}
    times = hourly.get("time") or []

    winds = hourly.get("wind_speed_10m") or []
    rains = hourly.get("rain") or []
    snows = hourly.get("snowfall") or []
    temps = hourly.get("temperature_2m") or []
    codes = hourly.get("weather_code") or []

    wind_unit = units.get("wind_speed_10m")
    rain_unit = units.get("rain")
    snow_unit = units.get("snowfall")
    temp_unit = units.get("temperature_2m")

    hours_by_timestamp: dict[str, dict[str, Any]] = {}
    for i, time_str in enumerate(times):
        if not isinstance(time_str, str):
            continue
        hour_key = _parse_utc_hour_key(time_str)
        raw_wind = winds[i] if i < len(winds) else None
        raw_rain = rains[i] if i < len(rains) else None
        raw_snow = snows[i] if i < len(snows) else None
        raw_temp = temps[i] if i < len(temps) else None
        raw_code = codes[i] if i < len(codes) else None

        hours_by_timestamp[hour_key] = {
            "timestamp": hour_key,
            "wind_mph": _convert_wind_to_mph(raw_wind, wind_unit),
            "rain_in_hr": _convert_precip_to_inches(raw_rain, rain_unit, default_metric="mm"),
            "snow_in_hr": _convert_precip_to_inches(raw_snow, snow_unit, default_metric="cm"),
            "temp_f": _convert_temp_to_f(raw_temp, temp_unit),
            "weather_code": int(raw_code) if raw_code is not None else None,
        }

    return {
        "latitude": raw.get("latitude"),
        "longitude": raw.get("longitude"),
        "hours_by_timestamp": hours_by_timestamp,
    }


def fetch_hourly_forecasts(
    coordinates: Sequence[tuple[float, float]],
    *,
    forecast_days: int = DEFAULT_FORECAST_DAYS,
) -> dict[tuple[float, float], dict[str, Any]]:
    """Fetch hourly weather forecasts for a sequence of (lat, lon) points.

    Returns a mapping from rounded (lat, lon) keys to normalized hourly forecast dicts.
    """
    unique_keys: list[tuple[float, float]] = []
    seen: set[tuple[float, float]] = set()
    for lat, lon in coordinates:
        key = _round_coord_key(lat, lon)
        if key not in seen:
            seen.add(key)
            unique_keys.append(key)

    forecasts: dict[tuple[float, float], dict[str, Any]] = {}
    uncached_keys: list[tuple[float, float]] = []

    for key in unique_keys:
        cache_key = f"weather:{forecast_days}:{key[0]:.3f},{key[1]:.3f}"
        cached = cache.get(cache_key)
        if cached is not None:
            forecasts[key] = cached
        else:
            uncached_keys.append(key)

    if not uncached_keys:
        return forecasts

    base_url = getattr(settings, "OPEN_METEO_BASE_URL", "https://api.open-meteo.com/v1")

    for start in range(0, len(uncached_keys), MAX_BATCH_COORDINATES):
        batch = uncached_keys[start : start + MAX_BATCH_COORDINATES]
        lat_param = ",".join(f"{pt[0]:.3f}" for pt in batch)
        lon_param = ",".join(f"{pt[1]:.3f}" for pt in batch)

        data = request_json(
            "GET",
            f"{base_url}/forecast",
            params={
                "latitude": lat_param,
                "longitude": lon_param,
                "hourly": "wind_speed_10m,rain,snowfall,temperature_2m,weather_code",
                "wind_speed_unit": "mph",
                "precipitation_unit": "inch",
                "temperature_unit": "fahrenheit",
                "timezone": "UTC",
                "forecast_days": forecast_days,
            },
            service_name="Open-Meteo Weather",
        )

        if isinstance(data, dict):
            raw_items = [data]
        elif isinstance(data, list):
            raw_items = data
        else:
            raise ExternalServiceError(
                "Open-Meteo Weather returned an unexpected response structure.",
                status_code=502,
                code="upstream_invalid_payload",
            )

        if len(raw_items) != len(batch):
            logger.warning(
                "Open-Meteo batch length mismatch: expected %d, got %d",
                len(batch),
                len(raw_items),
            )

        for key, raw_item in zip(batch, raw_items):
            if not isinstance(raw_item, dict):
                continue
            normalized = _normalize_location_forecast(raw_item)
            forecasts[key] = normalized
            cache_key = f"weather:{forecast_days}:{key[0]:.3f},{key[1]:.3f}"
            cache.set(cache_key, normalized, timeout=WEATHER_CACHE_TTL_SECONDS)

    logger.info(
        "Weather forecast resolved for %d unique coordinate(s) (%d fetched live)",
        len(unique_keys),
        len(uncached_keys),
    )
    return forecasts


def lookup_checkpoint_forecast(
    forecasts_by_coord: dict[tuple[float, float], dict[str, Any]],
    lat: float,
    lon: float,
) -> dict[str, Any] | None:
    """Retrieve the normalized forecast entry matching a checkpoint's coordinates."""
    return forecasts_by_coord.get(_round_coord_key(lat, lon))


def extract_weather_at_time(
    forecast: dict[str, Any] | None,
    target_dt: datetime,
) -> dict[str, Any] | None:
    """Extract hourly weather dict for the nearest UTC hour, or None if unavailable."""
    if not forecast:
        return None
    hours_map = forecast.get("hours_by_timestamp") or {}
    hour_key = _nearest_utc_hour_key(target_dt)
    return hours_map.get(hour_key)


def build_forecast_48h_timeline(
    forecast: dict[str, Any] | None,
    start_dt: datetime,
    load_weight_lb: float,
    *,
    hours: int = 48,
) -> dict[str, Any]:
    """Evaluate 0..48h weather and risk timeline at one checkpoint for slider & heatmap."""
    utc_start = (
        start_dt.replace(tzinfo=timezone.utc)
        if start_dt.tzinfo is None
        else start_dt.astimezone(timezone.utc)
    )

    wind_series: list[float | None] = []
    rain_series: list[float | None] = []
    snow_series: list[float | None] = []
    temp_series: list[float | None] = []
    risk_levels: list[str] = []
    risk_scores: list[int | None] = []

    for offset in range(hours + 1):
        slot_dt = utc_start + timedelta(hours=offset)
        weather = extract_weather_at_time(forecast, slot_dt)
        risk = evaluate_checkpoint_risk(weather, load_weight_lb)

        wind_series.append(weather.get("wind_mph") if weather else None)
        rain_series.append(weather.get("rain_in_hr") if weather else None)
        snow_series.append(weather.get("snow_in_hr") if weather else None)
        temp_series.append(weather.get("temp_f") if weather else None)
        risk_levels.append(risk["overall_risk"])
        risk_scores.append(risk["risk_score"])

    return {
        "wind_mph": wind_series,
        "rain_in_hr": rain_series,
        "snow_in_hr": snow_series,
        "temp_f": temp_series,
        "risk_levels": risk_levels,
        "risk_scores": risk_scores,
    }
