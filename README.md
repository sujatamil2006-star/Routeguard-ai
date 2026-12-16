# RouteGuard AI — Weather-Aware Truck Routing

RouteGuard AI is a React + Django web application that helps truck drivers and dispatchers evaluate route alternatives using real-time weather forecasts, cargo load weight restrictions, and checkpoint arrival times.

## Key Capabilities

- **Multi-Route Generation (GraphHopper)**: Generates up to three alternative corridors between origin and destination.
- **Distance-Interpolated Checkpoints**: Places weather checkpoints every `10`, `25`, or `50` miles (including origin and destination) with Voronoi/midpoint corridor segment weights and proportional arrival ETAs.
- **Arrival-Time & 0–48h Forecast Weather (Open-Meteo)**: Fetches batched hourly forecasts (`wind_speed_10m`, `rain`, `snowfall`, `temperature_2m`, `weather_code`), matches each checkpoint's nearest UTC hour at arrival, and evaluates a 0–48 hour corridor timeline.
- **Deterministic Weather & Load Risk Engine**:
  - **Wind**: `<25` Low, `25–34` Moderate, `35–44` High, `45–54` Severe, `>=55` No Travel.
  - **Rain**: `<0.10` Low, `0.10–0.24` Moderate, `0.25–0.49` High, `0.50–1.00` (inclusive) Severe, `>1.00` No Travel.
  - **Snow**: `<0.5` Low, `0.5–0.99` Moderate, `1.0–1.99` High, `2.0–3.0` (inclusive) Severe, `>3.0` No Travel.
  - **Additional Load Rules**:
    - Wind `>= 55 mph`: **No Travel** for any load.
    - Wind `45–54 mph` and load `> 30,000 lb`: **No Travel**.
    - Wind `35–44 mph` and load `> 40,000 lb`: **Severe**.
  - **Missing Weather**: Never silently classified as `Low` (explicitly raises `MissingWeatherDataError` or classifies checkpoint as `Unknown`).
- **Lexicographical Route Recommendation**:
  1. Fewest `No Travel` miles (when any route contains `No Travel`)
  2. Fewest `Severe` miles
  3. Fewest `High` miles
  4. Lowest distance-weighted average risk
  5. Shortest travel time
- **Interactive MapLibre Dashboard**: Three route geometries, risk-colored checkpoint markers, origin/destination pins, toggleable corridor weather heatmap (`Overall Risk`, `Wind`, `Precip`), 0–48h forecast slider, route comparison cards, and checkpoint telemetry inspector.

---

## Project Structure

```text
RouteGuardAI/
├── backend/
│   ├── config/                # Django settings, URLs, ASGI/WSGI
│   ├── routing/
│   │   ├── models.py          # TripAnalysis SQLite persistence model
│   │   ├── serializers.py     # DRF request validation
│   │   ├── views.py           # /health/, /config/, /analyze/, /analysis/<id>/
│   │   ├── services/
│   │   │   ├── analyzer.py             # End-to-end analysis pipeline
│   │   │   ├── checkpoint_generator.py # Geodesic interpolation, Voronoi weights & ETAs
│   │   │   ├── geocoding.py            # GraphHopper geocoding + coordinate parsing
│   │   │   ├── http_client.py          # Shared timeout, error handling & safe logging
│   │   │   ├── recommendation.py       # Lexicographical ranking & explanation
│   │   │   ├── risk_engine.py          # Wind, rain, snow, load & missing-data rules
│   │   │   ├── route_provider.py       # GraphHopper alternative route generation
│   │   │   └── weather_provider.py     # Open-Meteo batch forecasts & 48h timeline
│   │   └── tests/             # Automated unit & API integration tests
│   ├── .env.example
│   ├── Procfile
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   │   ├── CheckpointDetails.jsx
│   │   │   ├── DashboardLayout.jsx
│   │   │   ├── ForecastSlider.jsx
│   │   │   ├── RiskLegend.jsx
│   │   │   ├── RouteComparison.jsx
│   │   │   ├── RouteMap.jsx
│   │   │   ├── RouteSummary.jsx
│   │   │   ├── TripForm.jsx
│   │   │   └── WeatherHeatmap.jsx
│   │   ├── services/api.js
│   │   ├── utils/riskUtils.js
│   │   └── App.jsx
│   ├── .env.example
│   ├── package.json
│   └── vite.config.js
└── docs/
    └── ARCHITECTURE.md
```

---

## Local Setup & Running

### 1. Backend (Django 5.2 + Python 3.12)

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
# Edit .env and set GRAPHHOPPER_API_KEY=<your-graphhopper-key>
python manage.py migrate
python manage.py runserver 8000
```

### 2. Frontend (React + Vite + Tailwind + MapLibre GL JS)

```powershell
cd frontend
npm install
Copy-Item .env.example .env
npm run dev
```

Open `http://localhost:5173` in your browser.

---

## API Endpoints

- `GET /api/health/` — Service health check.
- `GET /api/config/` — Supported checkpoint intervals (`[10, 25, 50]`), forecast horizon (`48`), and risk levels.
- `POST /api/analyze/` — Validates trip input, runs full analysis, persists to SQLite, and returns ranked routes + checkpoints + 48h timeline.
  ```json
  {
    "origin": "Chicago, IL",
    "destination": "Indianapolis, IN",
    "departure_time": "2026-12-15T08:00:00Z",
    "load_weight_lb": 42000,
    "checkpoint_interval": 25
  }
  ```
- `GET /api/analysis/<id>/` — Retrieves a previously persisted `TripAnalysis` record by ID.

---

## Testing & Verification

Run all backend unit and API tests (from `backend/`):

```powershell
cd backend
.\.venv\Scripts\python.exe manage.py test -v 2
```

Run frontend linter and production build:

```powershell
npm --prefix frontend run lint
npm --prefix frontend run build
```

---

## External API Limitations

1. **Standard Road Profile (`car`)**: GraphHopper's standard hosted routing uses passenger-vehicle road networks (`profile="car"`). It does **not** enforce commercial truck legal routing constraints such as bridge weight limits, low-clearance overpasses, hazmat prohibitions, or truck-restricted parkways. Drivers must verify legal truck suitability with commercial navigation before dispatch.
2. **Weather Grid & Temporal Resolution**: Open-Meteo provides hourly gridded forecast data (up to 7 days ahead). Checkpoint ETAs are matched to the nearest UTC hour; forecast timestamps outside Open-Meteo's returned window or containing null fields are explicitly flagged as `Unknown` and never treated as `Low` risk.

---

## Deployment Notes

- Set `DJANGO_DEBUG=False`, a strong `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS`, and `GRAPHHOPPER_API_KEY` in the backend environment.
- Run `python manage.py migrate` and `python manage.py collectstatic --noinput`.
- Serve the backend with Gunicorn (`Procfile`: `web: gunicorn config.wsgi:application --bind 0.0.0.0:$PORT --workers 3 --timeout 60`).
- Build the frontend (`npm --prefix frontend run build`) with `VITE_API_BASE_URL` pointing to your deployed backend `/api` URL, and serve `frontend/dist/` via CDN or static web host.
