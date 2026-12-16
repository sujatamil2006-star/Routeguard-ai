"""Unit tests for weather and truck-load risk classification engine."""

from django.test import SimpleTestCase

from routing.services.risk_engine import (
    MissingWeatherDataError,
    UNKNOWN_RISK,
    calculate_checkpoint_risk,
    classify_rain,
    classify_snow,
    classify_wind,
    evaluate_checkpoint_risk,
)


class RiskEngineTests(SimpleTestCase):
    def test_wind_thresholds_and_boundaries(self):
        cases = [
            (0, "Low"),
            (20, "Low"),
            (24.99, "Low"),
            (25, "Moderate"),
            (34.99, "Moderate"),
            (35, "High"),
            (44.99, "High"),
            (45, "Severe"),
            (54.99, "Severe"),
            (55, "No Travel"),
            (80, "No Travel"),
        ]
        for wind, expected in cases:
            with self.subTest(wind=wind):
                self.assertEqual(classify_wind(wind), expected)

    def test_rain_thresholds_and_inclusive_severe_upper_bound(self):
        cases = [
            (0.0, "Low"),
            (0.05, "Low"),
            (0.099, "Low"),
            (0.10, "Moderate"),
            (0.249, "Moderate"),
            (0.25, "High"),
            (0.499, "High"),
            (0.50, "Severe"),
            (0.75, "Severe"),
            (1.00, "Severe"),
            (1.001, "No Travel"),
            (2.50, "No Travel"),
        ]
        for rain, expected in cases:
            with self.subTest(rain=rain):
                self.assertEqual(classify_rain(rain), expected)

    def test_snow_thresholds_and_inclusive_severe_upper_bound(self):
        cases = [
            (0.0, "Low"),
            (0.2, "Low"),
            (0.499, "Low"),
            (0.5, "Moderate"),
            (0.999, "Moderate"),
            (1.0, "High"),
            (1.999, "High"),
            (2.0, "Severe"),
            (2.5, "Severe"),
            (3.0, "Severe"),
            (3.001, "No Travel"),
            (5.0, "No Travel"),
        ]
        for snow, expected in cases:
            with self.subTest(snow=snow):
                self.assertEqual(classify_snow(snow), expected)

    def test_heavy_load_wind_rule(self):
        # Wind 35-44 mph and load > 40,000 lb -> Severe
        over_40k = calculate_checkpoint_risk(40, 0, 0, 45000)
        self.assertEqual(over_40k["overall_risk"], "Severe")
        self.assertEqual(over_40k["risk_score"], 3)
        self.assertIsNotNone(over_40k["load_rule_applied"])

        at_40k = calculate_checkpoint_risk(44.9, 0, 0, 40000)
        self.assertEqual(at_40k["overall_risk"], "High")
        self.assertIsNone(at_40k["load_rule_applied"])

        just_over_40k = calculate_checkpoint_risk(35, 0, 0, 40001)
        self.assertEqual(just_over_40k["overall_risk"], "Severe")

        # Wind below 35 mph does not trigger heavy load rule
        under_35 = calculate_checkpoint_risk(34.9, 0, 0, 60000)
        self.assertEqual(under_35["overall_risk"], "Moderate")

    def test_medium_load_wind_rule(self):
        # Wind 45-54 mph and load > 30,000 lb -> No Travel
        over_30k = calculate_checkpoint_risk(50, 0, 0, 35000)
        self.assertEqual(over_30k["overall_risk"], "No Travel")
        self.assertEqual(over_30k["risk_score"], 4)
        self.assertIsNotNone(over_30k["load_rule_applied"])

        at_30k = calculate_checkpoint_risk(45, 0, 0, 30000)
        self.assertEqual(at_30k["overall_risk"], "Severe")
        self.assertIsNone(at_30k["load_rule_applied"])

        just_over_30k = calculate_checkpoint_risk(45, 0, 0, 30001)
        self.assertEqual(just_over_30k["overall_risk"], "No Travel")

    def test_no_travel_for_any_load(self):
        for load in (0, 10000, 30000, 80000):
            with self.subTest(load=load):
                result = calculate_checkpoint_risk(55, 0, 0, load)
                self.assertEqual(result["overall_risk"], "No Travel")
                self.assertEqual(result["risk_score"], 4)

    def test_highest_applicable_risk_across_hazards(self):
        # Moderate wind, Low rain, Severe snow -> Severe
        result = calculate_checkpoint_risk(28, 0.02, 2.5, 20000)
        self.assertEqual(result["wind_risk"], "Moderate")
        self.assertEqual(result["rain_risk"], "Low")
        self.assertEqual(result["snow_risk"], "Severe")
        self.assertEqual(result["overall_risk"], "Severe")

        # Load escalation is still overridden by even higher precipitation hazard
        rain_no_travel = calculate_checkpoint_risk(36, 1.2, 0.0, 45000)
        self.assertEqual(rain_no_travel["overall_risk"], "No Travel")

    def test_negative_and_invalid_inputs_raise_value_error(self):
        with self.assertRaises(ValueError):
            classify_wind(-0.1)
        with self.assertRaises(ValueError):
            classify_rain(-0.01)
        with self.assertRaises(ValueError):
            classify_snow(-1.0)
        with self.assertRaises(ValueError):
            calculate_checkpoint_risk(10, 0, 0, -500)
        with self.assertRaises(ValueError):
            classify_wind("fast")
        with self.assertRaises(ValueError):
            classify_rain(True)
        with self.assertRaises(ValueError):
            classify_snow(float("inf"))
        with self.assertRaises(ValueError):
            calculate_checkpoint_risk(10, 0, 0, None)
        with self.assertRaises(ValueError):
            calculate_checkpoint_risk(10, 0, 0, False)

    def test_missing_weather_data_is_never_classified_as_low(self):
        for bad_val in (None, float("nan")):
            with self.subTest(bad_val=bad_val):
                with self.assertRaises(MissingWeatherDataError):
                    classify_wind(bad_val)
                with self.assertRaises(MissingWeatherDataError):
                    classify_rain(bad_val)
                with self.assertRaises(MissingWeatherDataError):
                    classify_snow(bad_val)
                with self.assertRaises(MissingWeatherDataError):
                    calculate_checkpoint_risk(bad_val, 0.0, 0.0, 20000)

        missing_all = evaluate_checkpoint_risk(None, 25000)
        self.assertEqual(missing_all["overall_risk"], UNKNOWN_RISK)
        self.assertNotEqual(missing_all["overall_risk"], "Low")
        self.assertIsNone(missing_all["risk_score"])
        self.assertTrue(missing_all["weather_missing"])
        self.assertEqual(
            missing_all["missing_fields"],
            ["wind_mph", "rain_in_hr", "snow_in_hr"],
        )

        partial = evaluate_checkpoint_risk(
            {"wind_mph": 10.0, "rain_in_hr": None, "snow_in_hr": 0.0},
            25000,
        )
        self.assertEqual(partial["overall_risk"], UNKNOWN_RISK)
        self.assertNotEqual(partial["overall_risk"], "Low")
        self.assertIsNone(partial["risk_score"])
        self.assertTrue(partial["weather_missing"])
        self.assertEqual(partial["missing_fields"], ["rain_in_hr"])
