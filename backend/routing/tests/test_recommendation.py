"""Unit tests for lexicographical route recommendation and risk summary."""

from django.test import SimpleTestCase

from routing.services.recommendation import recommend_routes, summarize_route_risk
from routing.services.risk_engine import RISK_SCORES, UNKNOWN_RISK


def _cp(segment_miles: float, risk: str) -> dict:
    return {
        "segment_miles": segment_miles,
        "overall_risk": risk,
        "risk_score": None if risk == UNKNOWN_RISK else RISK_SCORES[risk],
    }


class RecommendationTests(SimpleTestCase):
    def test_severe_miles_beats_lower_average_risk(self):
        # Route A has 10 Severe miles and 90 Low miles -> avg risk = 0.30
        # Route B has 0 Severe miles, 0 High miles, 100 Moderate miles -> avg risk = 1.00
        # Exact lexicographical order must pick Route B (fewest Severe miles), NOT Route A!
        route_a = {
            "route_id": "route_a",
            "name": "Route A",
            "duration_seconds": 3600,
            "checkpoints": [_cp(10.0, "Severe"), _cp(90.0, "Low")],
        }
        route_b = {
            "route_id": "route_b",
            "name": "Route B",
            "duration_seconds": 5400,
            "checkpoints": [_cp(100.0, "Moderate")],
        }
        result = recommend_routes([route_a, route_b])
        self.assertEqual(result["recommended_route_id"], "route_b")
        self.assertEqual(result["decision_criterion"], "severe_miles")
        self.assertIn("Severe", result["selection_reason"])

    def test_high_miles_tiebreaker_after_severe_miles(self):
        # Both routes have 0 Severe miles.
        # Route A has 20 High miles and 80 Low miles -> avg risk = 0.40
        # Route B has 10 High miles and 90 Moderate miles -> avg risk = 1.10
        # Must pick Route B (fewest High miles).
        route_a = {
            "route_id": "route_a",
            "name": "Route A",
            "duration_seconds": 3600,
            "checkpoints": [_cp(20.0, "High"), _cp(80.0, "Low")],
        }
        route_b = {
            "route_id": "route_b",
            "name": "Route B",
            "duration_seconds": 4500,
            "checkpoints": [_cp(10.0, "High"), _cp(90.0, "Moderate")],
        }
        result = recommend_routes([route_a, route_b])
        self.assertEqual(result["recommended_route_id"], "route_b")
        self.assertEqual(result["decision_criterion"], "high_miles")
        self.assertIn("High", result["selection_reason"])

    def test_weighted_average_risk_tiebreaker_with_unequal_segments(self):
        # Both have 0 Severe, 10 High miles, 100 total miles.
        # Route A: 10 High (score 2) + 40 Moderate (1) + 50 Low (0) -> avg = 60/100 = 0.60
        # Route B: 10 High (score 2) + 10 Moderate (1) + 80 Low (0) -> avg = 30/100 = 0.30
        route_a = {
            "route_id": "route_a",
            "name": "Route A",
            "duration_seconds": 3000,
            "checkpoints": [_cp(10.0, "High"), _cp(40.0, "Moderate"), _cp(50.0, "Low")],
        }
        route_b = {
            "route_id": "route_b",
            "name": "Route B",
            "duration_seconds": 4000,
            "checkpoints": [_cp(10.0, "High"), _cp(10.0, "Moderate"), _cp(80.0, "Low")],
        }
        result = recommend_routes([route_a, route_b])
        self.assertEqual(result["recommended_route_id"], "route_b")
        self.assertEqual(result["decision_criterion"], "weighted_avg_risk")
        self.assertAlmostEqual(result["ranked_routes"][0]["risk_summary"]["weighted_avg_risk"], 0.30)
        self.assertAlmostEqual(result["ranked_routes"][1]["risk_summary"]["weighted_avg_risk"], 0.60)

    def test_shortest_travel_time_final_tiebreaker(self):
        route_slow = {
            "route_id": "route_slow",
            "name": "Route Slow",
            "duration_seconds": 7200,
            "checkpoints": [_cp(50.0, "Low"), _cp(50.0, "Moderate")],
        }
        route_fast = {
            "route_id": "route_fast",
            "name": "Route Fast",
            "duration_seconds": 5400,
            "checkpoints": [_cp(50.0, "Low"), _cp(50.0, "Moderate")],
        }
        result = recommend_routes([route_slow, route_fast])
        self.assertEqual(result["recommended_route_id"], "route_fast")
        self.assertEqual(result["decision_criterion"], "duration_seconds")
        self.assertIn("travel time", result["selection_reason"])

    def test_no_travel_miles_ranked_worse_than_severe(self):
        route_no_travel = {
            "route_id": "route_nt",
            "name": "Route NT",
            "duration_seconds": 3000,
            "checkpoints": [_cp(10.0, "No Travel"), _cp(90.0, "Low")],
        }
        route_severe = {
            "route_id": "route_sev",
            "name": "Route Sev",
            "duration_seconds": 4000,
            "checkpoints": [_cp(20.0, "Severe"), _cp(80.0, "Low")],
        }
        result = recommend_routes([route_no_travel, route_severe])
        self.assertEqual(result["recommended_route_id"], "route_sev")
        self.assertEqual(result["decision_criterion"], "no_travel_miles")

    def test_missing_weather_never_scored_as_low_and_sorts_last(self):
        route_unknown = {
            "route_id": "route_unknown",
            "name": "Route Unknown",
            "duration_seconds": 2000,
            "checkpoints": [_cp(50.0, UNKNOWN_RISK)],
        }
        route_known = {
            "route_id": "route_known",
            "name": "Route Known",
            "duration_seconds": 3600,
            "checkpoints": [_cp(50.0, "Moderate")],
        }
        summary = summarize_route_risk(route_unknown)
        self.assertEqual(summary["unknown_miles"], 50.0)
        self.assertEqual(summary["low_miles"], 0.0)
        self.assertIsNone(summary["weighted_avg_risk"])
        self.assertTrue(summary["has_missing_weather"])

        result = recommend_routes([route_unknown, route_known])
        self.assertEqual(result["recommended_route_id"], "route_known")

    def test_invalid_recommendation_inputs_raise_value_error(self):
        with self.assertRaises(ValueError):
            recommend_routes([])
        with self.assertRaises(ValueError):
            summarize_route_risk({"duration_seconds": 100, "checkpoints": []})
        with self.assertRaises(ValueError):
            summarize_route_risk(
                {
                    "duration_seconds": 100,
                    "checkpoints": [{"segment_miles": 10, "overall_risk": "Invalid"}],
                }
            )
