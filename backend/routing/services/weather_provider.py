"""Hourly weather forecast provider (Open-Meteo primary, MET Norway fallback)."""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from typing import Any, Sequence

from django.conf import settings
from django.core.cache import cache

from routing.services.http_client import ExternalServiceError, request_json
from routing.services.risk_engine import evaluate_checkpoint_risk

logger = logging.getLogger("routing")

WEATHER_CACHE_TTL_SECONDS: int = 1800  # 30 minutes
MAX_BATCH_COORDINATES: int = 40
DEFAULT_FORECAST_DAYS: int = 4
MET_NORWAY_URL: str = "https://api.met.no/weatherapi/locationforecast/2.0/compact"
MET_NORWAY_HEADERS: dict[str, str] = {
    "User-Agent": "RouteGuardAI/1.0 (https://github.com/sujatamil2006-star/Routeguard-ai)"
}

WEATHER_LIMITATIONS_NOTE: str = (
    "Weather forecasts use Open-Meteo hourly gridded model data (with automatic "
    "MET Norway Locationforecast fallback on rate limits), matched to each "
    "checkpoint's nearest hour."
)


def _round_coord_key(lat: float, lon: float) -> tuple[float, float]:
    """Round coordinates to 3 decimals (~110m) for lookup mapping."""
    return (round(float(lat), 3), round(float(lon), 3))


def _round_grid_key(lat: float, lon: float) -> tuple[float, float]:
    """Round coordinates to 2 decimals (~1.1 km) for API batch/cache efficiency."""
    return (round(float(lat), 2), round(float(lon), 2))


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
    """Normalize an ISO timestamp string to 'YYYY-MM-DDTHH:00Z'."""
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


def _normalize_met_norway_forecast(raw: dict[str, Any], lat: float, lon: float) -> dict[str, Any]:
    """Normalize MET Norway Locationforecast compact response into our hourly index."""
    timeseries = ((raw.get("properties") or {}).get("timeseries")) or []
    hours_by_timestamp: dict[str, dict[str, Any]] = {}

    for entry in timeseries:
        time_str = entry.get("time")
        if not isinstance(time_str, str):
            continue
        hour_key = _parse_utc_hour_key(time_str)
        data = entry.get("data") or {}
        instant = (data.get("instant") or {}).get("details") or {}

        raw_wind_ms = instant.get("wind_speed")
        raw_temp_c = instant.get("air_temperature")

        next_1h = data.get("next_1_hours") or {}
        next_6h = data.get("next_6_hours") or {}
        precip_mm: float | None = None
        symbol_code = ""

        if "precipitation_amount" in (next_1h.get("details") or {}):
            precip_mm = next_1h["details"]["precipitation_amount"]
            symbol_code = str((next_1h.get("summary") or {}).get("symbol_code") or "")
        elif "precipitation_amount" in (next_6h.get("details") or {}):
            raw_6h = next_6h["details"]["precipitation_amount"]
            precip_mm = (float(raw_6h) / 6.0) if raw_6h is not None else None
            symbol_code = str((next_6h.get("summary") or {}).get("symbol_code") or "")

        rain_in_hr: float | None = None
        snow_in_hr: float | None = None
        if precip_mm is not None:
            precip_in = float(precip_mm) / 25.4
            sym = symbol_code.lower()
            if "snow" in sym and "sleet" not in sym:
                rain_in_hr = 0.0
                snow_in_hr = round(precip_in * 10.0, 4)  # standard 10:1 snow-to-liquid ratio
            elif "sleet" in sym:
                rain_in_hr = round(precip_in * 0.5, 4)
                snow_in_hr = round(precip_in * 5.0, 4)
            else:
                rain_in_hr = round(precip_in, 4)
                snow_in_hr = 0.0

        hours_by_timestamp[hour_key] = {
            "timestamp": hour_key,
            "wind_mph": _convert_wind_to_mph(raw_wind_ms, "m/s"),
            "rain_in_hr": rain_in_hr,
            "snow_in_hr": snow_in_hr,
            "temp_f": _convert_temp_to_f(raw_temp_c, "°C"),
            "weather_code": None,
        }

    return {
        "latitude": lat,
        "longitude": lon,
        "hours_by_timestamp": hours_by_timestamp,
    }


def _fetch_from_open_meteo(
    grid_keys: list[tuple[float, float]],
    forecast_days: int,
) -> dict[tuple[float, float], dict[str, Any]]:
    """Fetch batched forecasts from Open-Meteo for uncached grid keys."""
    base_url = getattr(settings, "OPEN_METEO_BASE_URL", "https://api.open-meteo.com/v1")
    results: dict[tuple[float, float], dict[str, Any]] = {}

    for start in range(0, len(grid_keys), MAX_BATCH_COORDINATES):
        batch = grid_keys[start : start + MAX_BATCH_COORDINATES]
        lat_param = ",".join(f"{pt[0]:.2f}" for pt in batch)
        lon_param = ",".join(f"{pt[1]:.2f}" for pt in batch)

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
            if isinstance(raw_item, dict):
                results[key] = _normalize_location_forecast(raw_item)

    return results


def _fetch_single_met_norway(key: tuple[float, float]) -> tuple[tuple[float, float], dict[str, Any]]:
    lat, lon = key
    data = request_json(
        "GET",
        MET_NORWAY_URL,
        params={"lat": f"{lat:.2f}", "lon": f"{lon:.2f}"},
        headers=MET_NORWAY_HEADERS,
        service_name="MET Norway Weather",
    )
    if not isinstance(data, dict):
        raise ExternalServiceError(
            "MET Norway Weather returned an invalid response.",
            status_code=502,
            code="upstream_invalid_payload",
        )
    return key, _normalize_met_norway_forecast(data, lat, lon)


def _fetch_from_met_norway(
    grid_keys: list[tuple[float, float]],
) -> dict[tuple[float, float], dict[str, Any]]:
    """Fetch hourly forecasts concurrently from MET Norway fallback API."""
    results: dict[tuple[float, float], dict[str, Any]] = {}
    max_workers = min(6, max(1, len(grid_keys)))
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {executor.submit(_fetch_single_met_norway, key): key for key in grid_keys}
        for future in as_completed(futures):
            key, normalized = future.result()
            results[key] = normalized
    return results


def fetch_hourly_forecasts(
    coordinates: Sequence[tuple[float, float]],
    *,
    forecast_days: int = DEFAULT_FORECAST_DAYS,
) -> dict[tuple[float, float], dict[str, Any]]:
    """Fetch hourly weather forecasts for a sequence of (lat, lon) points.

    Deduplicates coordinates at ~1.1 km grid precision, caches results, and falls
    back automatically to MET Norway if Open-Meteo rate-limits or times out.
    """
    coord_to_grid: dict[tuple[float, float], tuple[float, float]] = {}
    unique_grid_keys: list[tuple[float, float]] = []
    seen_grid: set[tuple[float, float]] = set()

    for lat, lon in coordinates:
        exact_key = _round_coord_key(lat, lon)
        grid_key = _round_grid_key(lat, lon)
        coord_to_grid[exact_key] = grid_key
        if grid_key not in seen_grid:
            seen_grid.add(grid_key)
            unique_grid_keys.append(grid_key)

    grid_forecasts: dict[tuple[float, float], dict[str, Any]] = {}
    uncached_grid_keys: list[tuple[float, float]] = []

    for grid_key in unique_grid_keys:
        cache_key = f"weather:{forecast_days}:{grid_key[0]:.2f},{grid_key[1]:.2f}"
        cached = cache.get(cache_key)
        if cached is not None:
            grid_forecasts[grid_key] = cached
        else:
            uncached_grid_keys.append(grid_key)

    if uncached_grid_keys:
        fetched: dict[tuple[float, float], dict[str, Any]]
        try:
            fetched = _fetch_from_open_meteo(uncached_grid_keys, forecast_days)
        except ExternalServiceError as exc:
            if exc.status_code in (429, 502, 504):
                logger.warning(
                    "Open-Meteo failed (%s); falling back to MET Norway for %d grid point(s)",
                    exc.code,
                    len(uncached_grid_keys),
                )
                fetched = _fetch_from_met_norway(uncached_grid_keys)
            else:
                raise

        for grid_key, normalized in fetched.items():
            grid_forecasts[grid_key] = normalized
            cache_key = f"weather:{forecast_days}:{grid_key[0]:.2f},{grid_key[1]:.2f}"
            cache.set(cache_key, normalized, timeout=WEATHER_CACHE_TTL_SECONDS)

        logger.info(
            "Weather forecast resolved for %d checkpoint coord(s) (%d unique grid cells fetched live)",
            len(coord_to_grid),
            len(uncached_grid_keys),
        )

    return {
        exact_key: grid_forecasts[grid_key]
        for exact_key, grid_key in coord_to_grid.items()
        if grid_key in grid_forecasts
    }


def lookup_checkpoint_forecast(
    forecasts_by_coord: dict[tuple[float, float], dict[str, Any]],
    lat: float,
    lon: float,
) -> dict[str, Any] | None:
    """Retrieve the normalized forecast entry matching a checkpoint's coordinates."""
    exact_key = _round_coord_key(lat, lon)
    if exact_key in forecasts_by_coord:
        return forecasts_by_coord[exact_key]
    return forecasts_by_coord.get(_round_grid_key(lat, lon))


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
