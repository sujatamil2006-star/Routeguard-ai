# RouteGuard AI — 5–10 Minute Loom Walkthrough Script

Target duration: **6–7 minutes** (crisp, clear, focused on correctness, architecture, and live UI).

---

## 0:00 – 0:45 | Introduction & Architecture
- Show the running app (`RouteGuard AI`) and briefly state the goal: helping truck drivers choose the safest route by combining weather forecasts, cargo weight restrictions, and travel time.
- Mention the stack:
  - **Frontend**: React, Vite, Tailwind CSS, Axios, MapLibre GL JS.
  - **Backend**: Django 5.2, Django REST Framework, SQLite (`TripAnalysis` persistence).
  - **External APIs**: GraphHopper (geocoding + 3 route alternatives) and Open-Meteo (hourly weather forecasts).

---

## 0:45 – 3:15 | Live Demo on the Map & Dashboard
- Enter a trip in the dark-navy sidebar (tip: pick a winter/windy corridor like `Denver, CO` → `Cheyenne, WY` or `Buffalo, NY` → `Cleveland, OH`, or any live corridor), set **Departure Time**, **Load Weight** (e.g., `42,000 lb`), and **25 mi** checkpoint interval, then click **Analyze Routes**.
- Point out:
  1. **Three real route alternatives** rendered in distinct colors on MapLibre (`route_1`, `route_2`, `route_3`) with Origin (`O`) and Destination (`D`) pins.
  2. **Recommended Route banner**: read the generated `selection_reason` explaining *which* lexicographical step decided the winner (`Severe` miles → `High` miles → distance-weighted average risk → travel time).
  3. **Risk-colored checkpoint markers & table**: click a checkpoint circle on the map and a row in `Corridor Checkpoints` to show wind, rain, snow, temperature, arrival ETA, and represented `segment_miles`.
  4. **Load weight rule demo** *(optional quick re-run)*: show how changing load weight above `30,000 lb` or `40,000 lb` escalates wind risk when wind reaches `35–44` or `45–54 mph`.
  5. **Weather Heatmap + 0–48h Forecast Slider**: toggle **0–48h Slider**, scrub across hours `+0h` to `+48h`, and switch heatmap metrics (`Overall Risk`, `Wind (mph)`, `Precip (in/hr)`).

---

## 3:15 – 5:15 | Backend Logic & Code Quality Walkthrough
- Open `backend/routing/services/` in your editor and briefly show the clean service separation:
  - `risk_engine.py`: exact half-open intervals (`<25`, `25–34`, `35–44`, `45–54`, `>=55` wind; inclusive `1.00` rain and `3.0` snow upper bounds), load rules, and `MissingWeatherDataError` / `Unknown` so missing data is never silently classified as `Low`.
  - `checkpoint_generator.py`: geodesic Haversine distance, polyline interpolation, proportional ETA calculation, and Voronoi/midpoint `segment_miles` so checkpoint weights sum exactly to route distance.
  - `recommendation.py`: exact lexicographical tuple sorting (never a single weighted score that overrides Severe/High safety).
  - `weather_provider.py` & `route_provider.py`: batched Open-Meteo requests (up to 40 coordinates per call), caching, timeouts, and explicit API limitations disclosure (`car` road profile vs commercial truck legal restrictions).

---

## 5:15 – 6:30 | Automated Tests & Wrap-Up
- Run `python manage.py test -v 2` in `backend/` showing all **37 tests** passing (wind/rain/snow thresholds, load rules, negative/invalid inputs, missing weather, checkpoint generation, ETAs, lexicographical ranking, mocked APIs, and serializer validation).
- Summarize deployment readiness (`README.md`, `render.yaml`, `Procfile`, `.env.example`) and finish cleanly.
