"""Route risk aggregation and lexicographical route recommendation service."""

from __future__ import annotations

import math
from typing import Any, Sequence

from routing.services.risk_engine import RISK_LEVELS, RISK_SCORES, UNKNOWN_RISK


def format_duration(duration_seconds: float) -> str:
    """Format duration in seconds into a concise human-readable string."""
    total_minutes = max(0, int(round(duration_seconds / 60.0)))
    hours, minutes = divmod(total_minutes, 60)
    if hours > 0:
        return f"{hours}h {minutes}m"
    return f"{minutes}m"


def summarize_route_risk(route: dict[str, Any]) -> dict[str, Any]:
    """Compute distance-weighted risk statistics for a single route."""
    checkpoints = route.get("checkpoints")
    if not checkpoints:
        raise ValueError("Route must contain at least one checkpoint to summarize risk.")

    duration_raw = route.get("duration_seconds")
    if duration_raw is None or isinstance(duration_raw, bool):
        raise ValueError("Route must include numeric duration_seconds.")
    duration_seconds = float(duration_raw)
    if math.isnan(duration_seconds) or math.isinf(duration_seconds) or duration_seconds < 0:
        raise ValueError("Route duration_seconds must be a non-negative finite number.")

    miles_by_level: dict[str, float] = {level: 0.0 for level in RISK_LEVELS}
    miles_by_level[UNKNOWN_RISK] = 0.0

    weighted_score_sum = 0.0
    known_miles = 0.0
    total_segment_miles = 0.0
    highest_known_score = -1

    for idx, cp in enumerate(checkpoints):
        seg_raw = cp.get("segment_miles")
        if seg_raw is None or isinstance(seg_raw, bool):
            raise ValueError(f"Checkpoint {idx} is missing numeric segment_miles.")
        seg_miles = float(seg_raw)
        if math.isnan(seg_miles) or math.isinf(seg_miles) or seg_miles < 0:
            raise ValueError(f"Checkpoint {idx} segment_miles must be non-negative and finite.")

        overall_risk = cp.get("overall_risk")
        if overall_risk not in RISK_SCORES and overall_risk != UNKNOWN_RISK:
            raise ValueError(
                f"Checkpoint {idx} has invalid overall_risk: {overall_risk!r}."
            )

        total_segment_miles += seg_miles
        miles_by_level[overall_risk] += seg_miles

        if overall_risk == UNKNOWN_RISK:
            # Never treat missing weather data as Low risk (score 0).
            continue

        score = cp.get("risk_score")
        if score is None:
            score = RISK_SCORES[overall_risk]
        weighted_score_sum += float(score) * seg_miles
        known_miles += seg_miles
        if int(score) > highest_known_score:
            highest_known_score = int(score)

    rounded_miles = {level: round(val, 4) for level, val in miles_by_level.items()}
    weighted_avg_risk = (
        round(weighted_score_sum / known_miles, 4) if known_miles > 0.0 else None
    )

    score_to_level = {score: level for level, score in RISK_SCORES.items()}
    if highest_known_score >= 0:
        max_risk = score_to_level[highest_known_score]
    else:
        max_risk = UNKNOWN_RISK

    return {
        "total_miles": round(total_segment_miles, 4),
        "known_weather_miles": round(known_miles, 4),
        "low_miles": rounded_miles["Low"],
        "moderate_miles": rounded_miles["Moderate"],
        "high_miles": rounded_miles["High"],
        "severe_miles": rounded_miles["Severe"],
        "no_travel_miles": rounded_miles["No Travel"],
        "unknown_miles": rounded_miles[UNKNOWN_RISK],
        "risk_miles": rounded_miles,
        "weighted_avg_risk": weighted_avg_risk,
        "max_risk": max_risk,
        "has_no_travel": rounded_miles["No Travel"] > 0.0,
        "has_missing_weather": rounded_miles[UNKNOWN_RISK] > 0.0,
        "duration_seconds": round(duration_seconds, 2),
        "duration_formatted": format_duration(duration_seconds),
    }


def _ranking_key(entry: dict[str, Any]) -> tuple[float, float, float, float, float, str]:
    """Build exact lexicographical sort key for route safety ranking.

    Priority:
      0. Fewest No Travel miles (strictly worse than Severe; 0 for all passable routes)
      1. Fewest Severe miles
      2. Fewest High miles
      3. Lowest distance-weighted average risk (missing weather sorts last, never as 0)
      4. Shortest travel time
    """
    summary = entry["risk_summary"]
    avg_risk = summary["weighted_avg_risk"]
    avg_risk_key = avg_risk if avg_risk is not None else float("inf")
    return (
        summary["no_travel_miles"],
        summary["severe_miles"],
        summary["high_miles"],
        avg_risk_key,
        summary["duration_seconds"],
        str(entry.get("route_id", "")),
    )


def _build_selection_explanation(ranked: list[dict[str, Any]]) -> tuple[str, str]:
    """Generate a clear, accurate explanation of why the top-ranked route won."""
    best = ranked[0]
    best_name = best.get("name") or str(best.get("route_id", "Route 1"))
    best_summary = best["risk_summary"]

    if len(ranked) == 1:
        reason = f"Selected {best_name} because it is the only available route."
        criterion = "only_route"
    else:
        others = ranked[1:]
        runner_up = others[0]
        runner_name = runner_up.get("name") or str(runner_up.get("route_id", "Runner-up"))
        runner_summary = runner_up["risk_summary"]

        if best_summary["no_travel_miles"] < runner_summary["no_travel_miles"]:
            criterion = "no_travel_miles"
            other_vals = ", ".join(
                f"{r['risk_summary']['no_travel_miles']:.1f} mi on {r.get('name') or r.get('route_id')}"
                for r in others
            )
            reason = (
                f"Selected {best_name} because it has the fewest No Travel risk miles "
                f"({best_summary['no_travel_miles']:.1f} mi vs. {other_vals})."
            )
        elif best_summary["severe_miles"] < runner_summary["severe_miles"]:
            criterion = "severe_miles"
            other_vals = ", ".join(
                f"{r['risk_summary']['severe_miles']:.1f} mi on {r.get('name') or r.get('route_id')}"
                for r in others
            )
            reason = (
                f"Selected {best_name} because it has the fewest Severe risk miles "
                f"({best_summary['severe_miles']:.1f} mi vs. {other_vals})."
            )
        elif best_summary["high_miles"] < runner_summary["high_miles"]:
            criterion = "high_miles"
            reason = (
                f"Selected {best_name} (tied at {best_summary['severe_miles']:.1f} Severe miles) "
                f"because it has the fewest High risk miles "
                f"({best_summary['high_miles']:.1f} mi vs. {runner_summary['high_miles']:.1f} mi on {runner_name})."
            )
        elif (
            best_summary["weighted_avg_risk"] is not None
            and (
                runner_summary["weighted_avg_risk"] is None
                or best_summary["weighted_avg_risk"] < runner_summary["weighted_avg_risk"]
            )
        ):
            criterion = "weighted_avg_risk"
            runner_avg = (
                f"{runner_summary['weighted_avg_risk']:.2f}"
                if runner_summary["weighted_avg_risk"] is not None
                else "unavailable"
            )
            reason = (
                f"Selected {best_name} (tied on Severe and High risk miles) because it has the "
                f"lowest distance-weighted average risk score "
                f"({best_summary['weighted_avg_risk']:.2f} vs. {runner_avg} on {runner_name})."
            )
        elif best_summary["duration_seconds"] < runner_summary["duration_seconds"]:
            criterion = "duration_seconds"
            reason = (
                f"Selected {best_name} (tied on Severe miles, High miles, and average risk score) "
                f"because it has the shortest travel time "
                f"({best_summary['duration_formatted']} vs. {runner_summary['duration_formatted']} on {runner_name})."
            )
        else:
            criterion = "tie_breaker"
            reason = (
                f"Selected {best_name}; all top safety metrics and travel time match {runner_name}."
            )

    if best_summary["has_no_travel"]:
        reason += (
            f" Warning: {best_summary['no_travel_miles']:.1f} miles on this route are rated "
            "No Travel—delaying departure is strongly advised."
        )
    if best_summary["has_missing_weather"]:
        reason += (
            f" Note: weather data was unavailable for {best_summary['unknown_miles']:.1f} miles."
        )
    return reason, criterion


def recommend_routes(routes: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """Rank route alternatives lexicographically and explain the recommendation."""
    if not routes:
        raise ValueError("At least one route is required for recommendation.")

    enriched: list[dict[str, Any]] = []
    for idx, route in enumerate(routes, start=1):
        route_copy = dict(route)
        route_copy.setdefault("route_id", f"route_{idx}")
        route_copy.setdefault("name", f"Route {idx}")
        route_copy["risk_summary"] = summarize_route_risk(route_copy)
        enriched.append(route_copy)

    ranked = sorted(enriched, key=_ranking_key)
    for rank, item in enumerate(ranked, start=1):
        item["rank"] = rank
        item["is_recommended"] = rank == 1

    selection_reason, decision_criterion = _build_selection_explanation(ranked)
    best = ranked[0]

    return {
        "recommended_route_id": best["route_id"],
        "recommended_route_name": best["name"],
        "selection_reason": selection_reason,
        "decision_criterion": decision_criterion,
        "ranked_routes": ranked,
    }
