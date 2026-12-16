"""Unit tests for checkpoint generation and ETA interpolation."""

from datetime import datetime, timedelta, timezone

from django.test import SimpleTestCase

from routing.services.checkpoint_generator import generate_checkpoints, haversine_miles


class CheckpointGeneratorTests(SimpleTestCase):
    def setUp(self):
        # Roughly ~69.1 miles along 1 degree of latitude at lon=0
        self.straight_route = [
            [0.0, 40.0],
            [0.0, 41.0],
        ]
        self.departure = datetime(2026, 12, 15, 8, 0, 0, tzinfo=timezone.utc)

    def test_generates_checkpoints_for_supported_intervals(self):
        for interval in (10, 25, 50):
            with self.subTest(interval=interval):
                checkpoints = generate_checkpoints(
                    coordinates=self.straight_route,
                    total_duration_seconds=3600,
                    departure_time=self.departure,
                    interval_miles=interval,
                    total_distance_miles=60.0,
                )
                self.assertTrue(checkpoints[0]["is_origin"])
                self.assertTrue(checkpoints[-1]["is_destination"])
                self.assertEqual(checkpoints[0]["mile_marker"], 0.0)
                self.assertEqual(checkpoints[-1]["mile_marker"], 60.0)
                total_seg = sum(cp["segment_miles"] for cp in checkpoints)
                self.assertAlmostEqual(total_seg, 60.0, places=4)

    def test_exact_25_mile_markers_and_voronoi_weights(self):
        checkpoints = generate_checkpoints(
            coordinates=self.straight_route,
            total_duration_seconds=3600,
            departure_time=self.departure,
            interval_miles=25,
            total_distance_miles=60.0,
        )
        self.assertEqual([cp["mile_marker"] for cp in checkpoints], [0.0, 25.0, 50.0, 60.0])
        self.assertEqual(
            [cp["segment_miles"] for cp in checkpoints],
            [12.5, 25.0, 17.5, 5.0],
        )

    def test_exact_multiple_distance_does_not_duplicate_destination(self):
        checkpoints = generate_checkpoints(
            coordinates=self.straight_route,
            total_duration_seconds=3000,
            departure_time=self.departure,
            interval_miles=25,
            total_distance_miles=50.0,
        )
        self.assertEqual([cp["mile_marker"] for cp in checkpoints], [0.0, 25.0, 50.0])
        self.assertEqual([cp["segment_miles"] for cp in checkpoints], [12.5, 25.0, 12.5])

    def test_short_route_below_interval_includes_origin_and_destination(self):
        checkpoints = generate_checkpoints(
            coordinates=self.straight_route,
            total_duration_seconds=600,
            departure_time=self.departure,
            interval_miles=25,
            total_distance_miles=8.0,
        )
        self.assertEqual(len(checkpoints), 2)
        self.assertEqual([cp["mile_marker"] for cp in checkpoints], [0.0, 8.0])
        self.assertEqual([cp["segment_miles"] for cp in checkpoints], [4.0, 4.0])

    def test_arrival_time_calculation_interpolates_linearly(self):
        checkpoints = generate_checkpoints(
            coordinates=self.straight_route,
            total_duration_seconds=7200,  # 2 hours for 100 miles -> 50 mph
            departure_time=self.departure,
            interval_miles=25,
            total_distance_miles=100.0,
        )
        expected_hours = [0.0, 0.5, 1.0, 1.5, 2.0]
        for cp, hours in zip(checkpoints, expected_hours):
            self.assertAlmostEqual(cp["elapsed_hours"], hours, places=4)
            self.assertEqual(cp["eta"], self.departure + timedelta(hours=hours))

    def test_naive_departure_time_normalized_to_utc(self):
        naive_dt = datetime(2026, 12, 15, 8, 0, 0)
        checkpoints = generate_checkpoints(
            coordinates=self.straight_route,
            total_duration_seconds=3600,
            departure_time=naive_dt,
            interval_miles=50,
            total_distance_miles=50.0,
        )
        self.assertEqual(checkpoints[0]["eta"].tzinfo, timezone.utc)
        self.assertEqual(checkpoints[-1]["eta"], datetime(2026, 12, 15, 9, 0, 0, tzinfo=timezone.utc))

    def test_derives_geodesic_distance_when_total_distance_omitted(self):
        expected_miles = haversine_miles(40.0, 0.0, 41.0, 0.0)
        checkpoints = generate_checkpoints(
            coordinates=self.straight_route,
            total_duration_seconds=3600,
            departure_time=self.departure,
            interval_miles=25,
        )
        self.assertAlmostEqual(checkpoints[-1]["mile_marker"], round(expected_miles, 2), places=2)
        self.assertAlmostEqual(sum(cp["segment_miles"] for cp in checkpoints), expected_miles, places=3)

    def test_invalid_inputs_raise_value_error(self):
        with self.assertRaises(ValueError):
            generate_checkpoints(self.straight_route, 3600, self.departure, interval_miles=15)
        with self.assertRaises(ValueError):
            generate_checkpoints([[0.0, 40.0]], 3600, self.departure, interval_miles=25)
        with self.assertRaises(ValueError):
            generate_checkpoints(self.straight_route, -10, self.departure, interval_miles=25)
        with self.assertRaises(ValueError):
            generate_checkpoints([[200.0, 40.0], [0.0, 41.0]], 3600, self.departure, interval_miles=25)
