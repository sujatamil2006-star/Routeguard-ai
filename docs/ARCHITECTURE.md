# RouteGuard AI — Architecture & Design Notes

## 1. End-to-End Analysis Flow

1. **Validation (`routing/serializers.py`)**: `AnalyzeRouteRequestSerializer` validates `origin`, `destination` (rejecting identical origin/destination), ISO-8601 `departure_time` (normalized to UTC), non-negative `load_weight_lb` (`0–200,000`), and `checkpoint_interval` (`10 | 25 | 50`).
2. **Geocoding (`routing/services/geocoding.py`)**: Resolves text queries via GraphHopper `/geocode` (cached 24h) or parses explicit `"lat, lon"` strings directly.
3. **Route Alternatives (`routing/services/route_provider.py`)**: Calls GraphHopper `/route` with `algorithm="alternative_route"` requesting 3 paths (`points_encoded=false`). If strict alternative thresholds yield fewer than 3 paths, executes a single relaxed-threshold retry and deduplicates paths.
4. **Checkpoint & ETA Generation (`routing/services/checkpoint_generator.py`)**: Places checkpoints every `interval_miles` plus origin (`0`) and destination (`total_distance_miles`). Each checkpoint receives a midpoint (Voronoi) `segment_miles` weight so `sum(segment_miles) == total_distance_miles`, and a proportionally interpolated `eta`.
5. **Batched Weather Forecasts (`routing/services/weather_provider.py`)**: Deduplicates coordinates across all routes (3 decimal places) and queries Open-Meteo `/forecast` in batches of up to 40 coordinates (cached 15m). Dynamically normalizes units (`mph`, `inch`, `°F`) using `hourly_units`.
6. **Risk Evaluation (`routing/services/risk_engine.py`)**: Evaluates wind, rain, snow, and truck load restrictions at each checkpoint's arrival ETA and across the 0–48h slider horizon (`hours 0..48`). Missing or `NaN` values yield `Unknown` (never silently `Low`).
7. **Recommendation (`routing/services/recommendation.py`)**: Computes distance-weighted risk exposure and sorts routes lexicographically by `(no_travel_miles, severe_miles, high_miles, weighted_avg_risk, duration_seconds)` with a human-readable `selection_reason`.
8. **Persistence (`routing/models.py`)**: Saves the completed analysis to `TripAnalysis` in SQLite so `/api/analysis/<id>/` and `?analysis=<id>` URL reloads retrieve results instantaneously.
