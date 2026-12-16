"""API endpoint validation, workflow integration, and persistence tests."""

from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from django.core.cache import cache
from django.test import TestCase
from rest_framework.test import APIClient

from routing.models import TripAnalysis


class RoutingAPITests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()

    def test_health_and_config_endpoints(self):
        health_resp = self.client.get("/api/health/")
        self.assertEqual(health_resp.status_code, 200)
        self.assertEqual(health_resp.json()["status"], "success")
        self.assertEqual(health_resp.json()["application"], "RouteGuard AI")

        config_resp = self.client.get("/api/config/")
        self.assertEqual(config_resp.status_code, 200)
        self.assertEqual(config_resp.json()["checkpoint_intervals"], [10, 25, 50])
        self.assertEqual(config_resp.json()["weather_forecast_hours"], 48)

    def test_analyze_validation_rejects_invalid_inputs(self):
        # Missing required fields
        resp_empty = self.client.post("/api/analyze/", {}, format="json")
        self.assertEqual(resp_empty.status_code, 400)
        self.assertIn("errors", resp_empty.json())

        # Negative load weight
        resp_neg_load = self.client.post(
            "/api/analyze/",
            {
                "origin": "Chicago, IL",
                "destination": "Detroit, MI",
                "departure_time": "2026-12-15T08:00:00Z",
                "load_weight_lb": -100,
                "checkpoint_interval": 25,
            },
            format="json",
        )
        self.assertEqual(resp_neg_load.status_code, 400)

        # Unsupported checkpoint interval
        resp_bad_interval = self.client.post(
            "/api/analyze/",
            {
                "origin": "Chicago, IL",
                "destination": "Detroit, MI",
                "departure_time": "2026-12-15T08:00:00Z",
                "load_weight_lb": 35000,
                "checkpoint_interval": 15,
            },
            format="json",
        )
        self.assertEqual(resp_bad_interval.status_code, 400)

        # Identical origin and destination
        resp_same = self.client.post(
            "/api/analyze/",
            {
                "origin": "Chicago, IL",
                "destination": "chicago, il",
                "departure_time": "2026-12-15T08:00:00Z",
                "load_weight_lb": 35000,
                "checkpoint_interval": 25,
            },
            format="json",
        )
        self.assertEqual(resp_same.status_code, 400)

    def test_get_nonexistent_analysis_returns_404(self):
        resp = self.client.get("/api/analysis/99999/")
        self.assertEqual(resp.status_code, 404)

    @patch("routing.services.analyzer.fetch_hourly_forecasts")
    @patch("routing.services.analyzer.fetch_route_alternatives")
    @patch("routing.services.analyzer.geocode_location")
    def test_analyze_and_retrieve_saved_analysis_end_to_end(
        self,
        mock_geocode,
        mock_routes,
        mock_weather,
    ):
        dep = datetime(2026, 12, 15, 8, 0, 0, tzinfo=timezone.utc)
        mock_geocode.side_effect = [
            {
                "query": "Chicago, IL",
                "display_name": "Chicago, Illinois, United States",
                "lat": 41.88,
                "lon": -87.63,
                "source": "graphhopper",
            },
            {
                "query": "Indianapolis, IN",
                "display_name": "Indianapolis, Indiana, United States",
                "lat": 39.77,
                "lon": -86.16,
                "source": "graphhopper",
            },
        ]

        mock_routes.return_value = {
            "provider": "graphhopper",
            "profile": "car",
            "route_count": 3,
            "limitations_note": "Standard car profile.",
            "routes": [
                {
                    "route_id": "route_1",
                    "name": "Route 1 (I-65)",
                    "corridor_label": "I-65",
                    "distance_miles": 180.0,
                    "distance_miles_exact": 180.0,
                    "duration_seconds": 10800.0,
                    "coordinates": [[-87.63, 41.88], [-86.90, 40.80], [-86.16, 39.77]],
                    "bbox": [-87.63, 39.77, -86.16, 41.88],
                },
                {
                    "route_id": "route_2",
                    "name": "Route 2 (US-41)",
                    "corridor_label": "US-41",
                    "distance_miles": 195.0,
                    "distance_miles_exact": 195.0,
                    "duration_seconds": 12000.0,
                    "coordinates": [[-87.63, 41.88], [-87.30, 40.70], [-86.16, 39.77]],
                    "bbox": [-87.63, 39.77, -86.16, 41.88],
                },
                {
                    "route_id": "route_3",
                    "name": "Route 3 (I-57)",
                    "corridor_label": "I-57",
                    "distance_miles": 210.0,
                    "distance_miles_exact": 210.0,
                    "duration_seconds": 12600.0,
                    "coordinates": [[-87.63, 41.88], [-87.50, 40.50], [-86.16, 39.77]],
                    "bbox": [-87.63, 39.77, -86.16, 41.88],
                },
            ],
        }

        def fake_weather(coords):
            hours = {
                (dep + timedelta(hours=h)).strftime("%Y-%m-%dT%H:00Z"): {
                    "timestamp": (dep + timedelta(hours=h)).strftime("%Y-%m-%dT%H:00Z"),
                    "wind_mph": 15.0,
                    "rain_in_hr": 0.0,
                    "snow_in_hr": 0.0,
                    "temp_f": 38.0,
                    "weather_code": 1,
                }
                for h in range(60)
            }
            out = {}
            for lat, lon in coords:
                key = (round(lat, 3), round(lon, 3))
                # Make only Route 1 corridor point (-86.90, 40.80) have 42 mph wind -> Severe for 45,000 lb load!
                point_hours = {k: dict(v) for k, v in hours.items()}
                if abs(lat - 40.80) < 0.25 and abs(lon - (-86.90)) < 0.25:
                    for v in point_hours.values():
                        v["wind_mph"] = 42.0
                out[key] = {"latitude": lat, "longitude": lon, "hours_by_timestamp": point_hours}
            return out

        mock_weather.side_effect = fake_weather

        resp = self.client.post(
            "/api/analyze/",
            {
                "origin": "Chicago, IL",
                "destination": "Indianapolis, IN",
                "departure_time": "2026-12-15T08:00:00Z",
                "load_weight_lb": 45000,
                "checkpoint_interval": 50,
            },
            format="json",
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()

        self.assertIn("analysis_id", data)
        self.assertEqual(len(data["routes"]), 3)
        self.assertEqual(len(data["forecast_hours"]), 49)
        self.assertEqual(len(data["forecast_timestamps"]), 49)
        # Route 1 encountered Severe wind for 45,000 lb load; Route 2 has 0 Severe and shortest time among safe routes!
        self.assertEqual(data["recommended_route_id"], "route_2")
        self.assertEqual(data["decision_criterion"], "duration_seconds")
        self.assertTrue(data["routes"][0]["is_recommended"])
        self.assertEqual(data["routes"][-1]["route_id"], "route_1")
        self.assertGreater(data["routes"][-1]["risk_summary"]["severe_miles"], 0)
        self.assertGreater(len(data["routes"][0]["checkpoints"]), 2)
        self.assertEqual(len(data["routes"][0]["checkpoints"][0]["forecast_48h"]["risk_levels"]), 49)

        # Verify persisted in SQLite and retrievable via GET /api/analysis/<id>/
        self.assertEqual(TripAnalysis.objects.count(), 1)
        get_resp = self.client.get(f"/api/analysis/{data['analysis_id']}/")
        self.assertEqual(get_resp.status_code, 200)
        self.assertEqual(get_resp.json()["analysis_id"], data["analysis_id"])
        self.assertEqual(get_resp.json()["recommended_route_id"], "route_2")
