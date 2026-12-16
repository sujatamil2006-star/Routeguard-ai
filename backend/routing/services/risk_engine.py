
"""Weather and truck-load risk classification engine for RouteGuard AI."""

from __future__ import annotations

import math
from typing import Any

RISK_LEVELS: tuple[str, ...] = ("Low", "Moderate", "High", "Severe", "No Travel")
UNKNOWN_RISK: str = "Unknown"

RISK_SCORES: dict[str, int] = {
    "Low": 0,
    "Moderate": 1,
    "High": 2,
    "Severe": 3,
    "No Travel": 4,
}


class MissingWeatherDataError(ValueError):
    """Raised when required weather telemetry is missing or NaN."""


def _validate_weather_value(value: Any, label: str) -> float:
    """Validate a non-negative finite weather measurement, rejecting missing values."""
    if value is None:
        raise MissingWeatherDataError(f"{label} measurement is missing.")
    if isinstance(value, bool):
        raise ValueError(f"{label} must be a numeric value, not bool.")
    try:
        numeric = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be a valid number.") from exc
    if math.isnan(numeric):
        raise MissingWeatherDataError(f"{label} measurement is missing (NaN).")
    if math.isinf(numeric):
        raise ValueError(f"{label} must be finite.")
    if numeric < 0:
        raise ValueError(f"{label} cannot be negative.")
    return numeric


def _validate_load_weight(load_weight_lb: Any) -> float:
    """Validate truck load weight in pounds as a non-negative finite number."""
    if load_weight_lb is None or isinstance(load_weight_lb, bool):
        raise ValueError("Load weight must be a numeric value.")
    try:
        numeric = float(load_weight_lb)
    except (TypeError, ValueError) as exc:
        raise ValueError("Load weight must be a valid number.") from exc
    if math.isnan(numeric) or math.isinf(numeric):
        raise ValueError("Load weight must be a finite number.")
    if numeric < 0:
        raise ValueError("Load weight cannot be negative.")
    return numeric


def classify_wind(wind: float) -> str:
    """Classify wind speed (mph) into a risk tier."""
    wind_val = _validate_weather_value(wind, "Wind")
    if wind_val < 25:
        return "Low"
    if wind_val < 35:
        return "Moderate"
    if wind_val < 45:
        return "High"
    if wind_val < 55:
        return "Severe"
    return "No Travel"


def classify_rain(rain: float) -> str:
    """Classify rainfall rate (in/hr) into a risk tier."""
    rain_val = _validate_weather_value(rain, "Rain")
    if rain_val < 0.10:
        return "Low"
    if rain_val < 0.25:
        return "Moderate"
    if rain_val < 0.50:
        return "High"
    if rain_val <= 1.00:
        return "Severe"
    return "No Travel"


def classify_snow(snow: float) -> str:
    """Classify snowfall rate (in/hr) into a risk tier."""
    snow_val = _validate_weather_value(snow, "Snow")
    if snow_val < 0.5:
        return "Low"
    if snow_val < 1.0:
        return "Moderate"
    if snow_val < 2.0:
        return "High"
    if snow_val <= 3.0:
        return "Severe"
    return "No Travel"


def calculate_checkpoint_risk(
    wind_mph: float,
    rain_in_hr: float,
    snow_in_hr: float,
    load_weight_lb: float,
) -> dict[str, Any]:
    """Calculate combined weather and load risk for a single checkpoint.

    Raises MissingWeatherDataError if any weather metric is None or NaN,
    and ValueError if any input is negative or invalid.
    """
    load_val = _validate_load_weight(load_weight_lb)
    wind_val = _validate_weather_value(wind_mph, "Wind")
    rain_val = _validate_weather_value(rain_in_hr, "Rain")
    snow_val = _validate_weather_value(snow_in_hr, "Snow")

    wind_risk = classify_wind(wind_val)
    rain_risk = classify_rain(rain_val)
    snow_risk = classify_snow(snow_val)

    risks = [wind_risk, rain_risk, snow_risk]
    load_rule_applied: str | None = None

    # Apply additional truck load restrictions based on wind speed and cargo weight.
    if wind_val >= 55:
        risks.append("No Travel")
        load_rule_applied = "Wind >= 55 mph: No Travel for any load"
    elif 45 <= wind_val < 55 and load_val > 30000:
        risks.append("No Travel")
        load_rule_applied = "Wind 45-54 mph with load > 30,000 lb: No Travel"
    elif 35 <= wind_val < 45 and load_val > 40000:
        risks.append("Severe")
        load_rule_applied = "Wind 35-44 mph with load > 40,000 lb: Severe"

    final_risk = max(risks, key=lambda risk: RISK_SCORES[risk])

    return {
        "wind_risk": wind_risk,
        "rain_risk": rain_risk,
        "snow_risk": snow_risk,
        "overall_risk": final_risk,
        "risk_score": RISK_SCORES[final_risk],
        "load_rule_applied": load_rule_applied,
        "weather_missing": False,
        "missing_fields": [],
    }


def evaluate_checkpoint_risk(
    weather: dict[str, Any] | None,
    load_weight_lb: float,
) -> dict[str, Any]:
    """Evaluate checkpoint risk from a weather dict, never treating missing data as Low.

    When weather or any required field is missing/NaN, returns overall_risk='Unknown'
    with weather_missing=True and risk_score=None.
    """
    load_val = _validate_load_weight(load_weight_lb)

    if weather is None:
        return {
            "wind_risk": UNKNOWN_RISK,
            "rain_risk": UNKNOWN_RISK,
            "snow_risk": UNKNOWN_RISK,
            "overall_risk": UNKNOWN_RISK,
            "risk_score": None,
            "load_rule_applied": None,
            "weather_missing": True,
            "missing_fields": ["wind_mph", "rain_in_hr", "snow_in_hr"],
        }

    field_classifiers = (
        ("wind_mph", "wind_risk", classify_wind),
        ("rain_in_hr", "rain_risk", classify_rain),
        ("snow_in_hr", "snow_risk", classify_snow),
    )
    partial_risks: dict[str, str] = {}
    missing_fields: list[str] = []

    for field_name, risk_key, classifier in field_classifiers:
        raw_value = weather.get(field_name)
        try:
            partial_risks[risk_key] = classifier(raw_value)
        except MissingWeatherDataError:
            partial_risks[risk_key] = UNKNOWN_RISK
            missing_fields.append(field_name)

    if missing_fields:
        return {
            **partial_risks,
            "overall_risk": UNKNOWN_RISK,
            "risk_score": None,
            "load_rule_applied": None,
            "weather_missing": True,
            "missing_fields": missing_fields,
        }

    return calculate_checkpoint_risk(
        wind_mph=weather["wind_mph"],
        rain_in_hr=weather["rain_in_hr"],
        snow_in_hr=weather["snow_in_hr"],
        load_weight_lb=load_val,
    )

