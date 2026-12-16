"""Unit tests for GraphHopper geocoding, routing, and Open-Meteo weather services."""

from datetime import datetime, timedelta, timezone
from unittest.mock import Mock, patch

import requests
from django.core.cache import cache
from django.test import SimpleTestCase, override_settings

from routing.services.geocoding import geocode_location
from routing.services.http_client import (
    ExternalServiceConfigError,
    ExternalServiceError,
    LocationNotFoundError,
    RouteNotFoundError,
)
from routing.services.route_provider import fetch_route_alternatives
from routing.services.weather_provider import (
    build_forecast_48h_timeline,
    extract_weather_at_time,
    fetch_hourly_forecasts,
)


def _mock_response(status_code=200, json_data=None, text=""):
    resp = Mock(spec=requests.Response)
    resp.status_code = status_code
    resp.text = text
    if json_data is None:
        resp.json.side_effect = ValueError("No JSON")
    else:
        resp.json.return_value = json_data
    return resp


class GeocodingServiceTests(SimpleTestCase):
    def setUp(self):
        cache.clear()

    @override_settings(GRAPHHOPPER_API_KEY="test-key")
    @patch("routing.services.http_client.requests.request")
    def test_geocode_location_success_and_caches(self, mock_request):
        mock_request.return_value = _mock_response(
            200,
            {
                "hits": [
                    {
                        "point": {"lat": 41.8781, "lng": -87.6298},
                        "name": "Chicago",
                        "city": "Chicago",
                        "state": "Illinois",
                        "country": "United States",
                    }
                ]
            },
        )
        first = geocode_location("Chicago, IL")
        second = geocode_location("  chicago,  il ")

        self.assertEqual(first["lat"], 41.8781)
        self.assertEqual(first["lon"], -87.6298)
        self.assertEqual(first["display_name"], "Chicago, Illinois, United States")
        self.assertEqual(second, first)
        self.assertEqual(mock_request.call_count, 1)

    def test_geocode_parses_explicit_coordinates_without_api(self):
        result = geocode_location("41.8781, -87.6298")
        self.assertEqual(result["lat"], 41.8781)
        self.assertEqual(result["lon"], -87.6298)
        self.assertEqual(result["source"], "coordinates")

    @override_settings(GRAPHHOPPER_API_KEY="")
    def test_geocode_missing_api_key_raises_config_error(self):
        with self.assertRaises(ExternalServiceConfigError):
            geocode_location("Dallas, TX")

    @override_settings(GRAPHHOPPER_API_KEY="test-key")
    @patch("routing.services.http_client.requests.request")
    def test_geocode_empty_hits_raises_location_not_found(self, mock_request):
        mock_request.return_value = _mock_response(200, {"hits": []})
        with self.assertRaises(LocationNotFoundError):
            geocode_location("Nowhereville XYZ")


class RouteProviderTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        self.origin = {"lat": 41.8781, "lon": -87.6298}
        self.dest = {"lat": 39.7684, "lon": -86.1581}

    @override_settings(GRAPHHOPPER_API_KEY="test-key")
    @patch("routing.services.http_client.requests.request")
    def test_fetch_three_route_alternatives(self, mock_request):
        paths = [
            {
                "distance": 290000.0,
                "time": 10800000,
                "points": {"type": "LineString", "coordinates": [[-87.63, 41.88], [-86.16, 39.77]]},
            },
            {
                "distance": 305000.0,
                "time": 11400000,
                "points": {"type": "LineString", "coordinates": [[-87.63, 41.88], [-86.90, 40.50], [-86.16, 39.77]]},
            },
            {
                "distance": 320000.0,
                "time": 12000000,
                "points": {"type": "LineString", "coordinates": [[-87.63, 41.88], [-87.10, 40.10], [-86.16, 39.77]]},
            },
        ]
        mock_request.return_value = _mock_response(200, {"paths": paths})
        result = fetch_route_alternatives(self.origin, self.dest)

        self.assertEqual(result["route_count"], 3)
        self.assertEqual(len(result["routes"]), 3)
        self.assertEqual(result["routes"][0]["route_id"], "route_1")
        self.assertAlmostEqual(result["routes"][0]["duration_seconds"], 10800.0)
        self.assertEqual(mock_request.call_count, 1)

    @override_settings(GRAPHHOPPER_API_KEY="test-key")
    @patch("routing.services.http_client.requests.request")
    def test_fetch_routes_relaxes_thresholds_if_fewer_than_three(self, mock_request):
        first_call = _mock_response(
            200,
            {
                "paths": [
                    {
                        "distance": 290000.0,
                        "time": 10800000,
                        "points": {"type": "LineString", "coordinates": [[-87.63, 41.88], [-86.16, 39.77]]},
                    }
                ]
            },
        )
        second_call = _mock_response(
            200,
            {
                "paths": [
                    {
                        "distance": 290000.0,
                        "time": 10800000,
                        "points": {"type": "LineString", "coordinates": [[-87.63, 41.88], [-86.16, 39.77]]},
                    },
                    {
                        "distance": 310000.0,
                        "time": 11500000,
                        "points": {"type": "LineString", "coordinates": [[-87.63, 41.88], [-86.80, 40.40], [-86.16, 39.77]]},
                    },
                ]
            },
        )
        mock_request.side_effect = [first_call, second_call]
        result = fetch_route_alternatives(self.origin, self.dest)
        self.assertEqual(result["route_count"], 2)
        self.assertEqual(mock_request.call_count, 2)

    @override_settings(GRAPHHOPPER_API_KEY="test-key")
    @patch("routing.services.http_client.requests.request")
    def test_fetch_routes_timeout_raises_external_error(self, mock_request):
        mock_request.side_effect = requests.Timeout("timed out")
        with self.assertRaises(ExternalServiceError) as ctx:
            fetch_route_alternatives(self.origin, self.dest)
        self.assertEqual(ctx.exception.status_code, 504)

    @override_settings(GRAPHHOPPER_API_KEY="test-key")
    @patch("routing.services.http_client.requests.request")
    def test_fetch_routes_empty_paths_raises_route_not_found(self, mock_request):
        mock_request.return_value = _mock_response(200, {"paths": []})
        with self.assertRaises(RouteNotFoundError):
            fetch_route_alternatives(self.origin, self.dest)


class WeatherProviderTests(SimpleTestCase):
    def setUp(self):
        cache.clear()

    @patch("routing.services.http_client.requests.request")
    def test_batch_weather_fetch_converts_units_and_preserves_missing(self, mock_request):
        start = datetime(2026, 12, 15, 8, 0, tzinfo=timezone.utc)
        times = [(start + timedelta(hours=h)).strftime("%Y-%m-%dT%H:00") for h in range(49)]

        mock_request.return_value = _mock_response(
            200,
            [
                {
                    "latitude": 41.88,
                    "longitude": -87.63,
                    "hourly_units": {
                        "wind_speed_10m": "mph",
                        "rain": "inch",
                        "snowfall": "cm",  # verify cm -> inch conversion
                        "temperature_2m": "°F",
                    },
                    "hourly": {
                        "time": times,
                        "wind_speed_10m": [20.0] + [10.0] * 48,
                        "rain": [0.0] * 49,
                        "snowfall": [2.54] + [0.0] * 48,  # 2.54 cm == 1.0 inch
                        "temperature_2m": [30.0] * 49,
                        "weather_code": [73] * 49,
                    },
                },
                {
                    "latitude": 39.77,
                    "longitude": -86.16,
                    "hourly_units": {
                        "wind_speed_10m": "mph",
                        "rain": "inch",
                        "snowfall": "inch",
                        "temperature_2m": "°F",
                    },
                    "hourly": {
                        "time": times,
                        "wind_speed_10m": [None] + [40.0] * 48,  # missing hour 0
                        "rain": [0.0] * 49,
                        "snowfall": [0.0] * 49,
                        "temperature_2m": [35.0] * 49,
                        "weather_code": [3] * 49,
                    },
                },
            ],
        )

        forecasts = fetch_hourly_forecasts([(41.88, -87.63), (39.77, -86.16)])
        w1 = extract_weather_at_time(forecasts[(41.88, -87.63)], start)
        self.assertIsNotNone(w1)
        self.assertAlmostEqual(w1["snow_in_hr"], 1.0, places=3)

        # Missing wind at hour 0 must yield Unknown in 48h timeline, never Low
        timeline = build_forecast_48h_timeline(forecasts[(39.77, -86.16)], start, 45000)
        self.assertEqual(len(timeline["risk_levels"]), 49)
        self.assertEqual(timeline["risk_levels"][0], "Unknown")
        self.assertIsNone(timeline["risk_scores"][0])
        # Hour 1: wind 40 mph with 45,000 lb load -> Severe
        self.assertEqual(timeline["risk_levels"][1], "Severe")

    @patch("routing.services.http_client.requests.request")
    def test_open_meteo_rate_limit_falls_back_to_met_norway(self, mock_request):
        start = datetime(2026, 12, 15, 8, 0, tzinfo=timezone.utc)
        met_payload = {
            "properties": {
                "timeseries": [
                    {
                        "time": start.strftime("%Y-%m-%dT%H:00:00Z"),
                        "data": {
                            "instant": {
                                "details": {
                                    "wind_speed": 10.0,  # ~22.37 mph
                                    "air_temperature": 0.0,  # 32.0 F
                                }
                            },
                            "next_1_hours": {
                                "summary": {"symbol_code": "heavysnow"},
                                "details": {"precipitation_amount": 5.08},  # 0.20 in liquid -> ~2.0 in snow
                            },
                        },
                    }
                ]
            }
        }
        mock_request.side_effect = [
            _mock_response(429, {"reason": "rate limit"}),
            _mock_response(200, met_payload),
        ]

        forecasts = fetch_hourly_forecasts([(41.88, -87.63)])
        weather = extract_weather_at_time(forecasts[(41.88, -87.63)], start)
        self.assertIsNotNone(weather)
        self.assertAlmostEqual(weather["wind_mph"], 22.37, places=2)
        self.assertAlmostEqual(weather["temp_f"], 32.0, places=1)
        self.assertAlmostEqual(weather["snow_in_hr"], 2.0, places=2)
        self.assertEqual(weather["rain_in_hr"], 0.0)
