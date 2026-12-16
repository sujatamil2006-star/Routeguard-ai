import { useEffect, useMemo, useState } from "react";
import { AlertTriangle, Compass } from "lucide-react";
import CheckpointDetails from "./components/CheckpointDetails";
import DashboardLayout from "./components/DashboardLayout";
import ForecastSlider from "./components/ForecastSlider";
import RiskLegend from "./components/RiskLegend";
import RouteComparison from "./components/RouteComparison";
import RouteMap from "./components/RouteMap";
import RouteSummary from "./components/RouteSummary";
import TripForm from "./components/TripForm";
import WeatherHeatmap from "./components/WeatherHeatmap";
import {
  analyzeRoutes,
  checkBackend,
  extractApiErrorMessage,
  getAnalysisById,
  getAppConfig,
} from "./services/api";

function getDefaultDepartureLocal() {
  const now = new Date();
  now.setMinutes(0, 0, 0);
  now.setHours(now.getHours() + 1);
  const pad = (n) => String(n).padStart(2, "0");
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}T${pad(
    now.getHours()
  )}:${pad(now.getMinutes())}`;
}

function pickInitialCheckpointIndex(route) {
  const cps = route?.checkpoints || [];
  if (!cps.length) return 0;
  const severeOrNoTravel = cps.find((c) =>
    ["No Travel", "Severe", "High"].includes(c.overall_risk)
  );
  return severeOrNoTravel ? severeOrNoTravel.index : cps[0].index;
}

export default function App() {
  const [backendStatus, setBackendStatus] = useState({
    ok: false,
    label: "Connecting...",
  });
  const [appConfig, setAppConfig] = useState({
    checkpoint_intervals: [10, 25, 50],
    weather_forecast_hours: 48,
  });

  const [formValues, setFormValues] = useState({
    origin: "",
    destination: "",
    departureTime: getDefaultDepartureLocal(),
    loadWeightLb: "35000",
    checkpointInterval: 25,
  });

  const [analysis, setAnalysis] = useState(null);
  const [selectedRouteId, setSelectedRouteId] = useState(null);
  const [selectedCheckpointIndex, setSelectedCheckpointIndex] = useState(0);
  const [timeMode, setTimeMode] = useState("eta");
  const [forecastHour, setForecastHour] = useState(0);
  const [showHeatmap, setShowHeatmap] = useState(true);
  const [heatmapMetric, setHeatmapMetric] = useState("risk");
  const [isLoading, setIsLoading] = useState(false);
  const [errorMessage, setErrorMessage] = useState("");
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  useEffect(() => {
    let active = true;
    async function loadInitialConfig() {
      try {
        const [health, config] = await Promise.all([
          checkBackend(),
          getAppConfig(),
        ]);
        if (!active) return;
        setBackendStatus({
          ok: health?.status === "success",
          label: "API Connected",
        });
        if (config?.checkpoint_intervals) {
          setAppConfig(config);
        }

        const params = new URLSearchParams(window.location.search);
        const savedId = params.get("analysis");
        if (savedId && /^\d+$/.test(savedId)) {
          setIsLoading(true);
          try {
            const saved = await getAnalysisById(savedId);
            if (!active) return;
            setAnalysis(saved);
            const bestId =
              saved.recommended_route_id || saved.routes?.[0]?.route_id || null;
            setSelectedRouteId(bestId);
            const bestRoute =
              saved.routes?.find((r) => r.route_id === bestId) ||
              saved.routes?.[0];
            setSelectedCheckpointIndex(pickInitialCheckpointIndex(bestRoute));
            if (saved.trip) {
              setFormValues((prev) => ({
                ...prev,
                origin: saved.trip.origin?.query || prev.origin,
                destination: saved.trip.destination?.query || prev.destination,
                loadWeightLb: String(
                  saved.trip.load_weight_lb ?? prev.loadWeightLb
                ),
                checkpointInterval:
                  saved.trip.checkpoint_interval_miles ??
                  prev.checkpointInterval,
              }));
            }
          } catch (err) {
            if (active) {
              setErrorMessage(extractApiErrorMessage(err));
            }
          } finally {
            if (active) setIsLoading(false);
          }
        }
      } catch {
        if (!active) return;
        setBackendStatus({
          ok: false,
          label: "API Unreachable",
        });
      }
    }
    loadInitialConfig();
    return () => {
      active = false;
    };
  }, []);

  const selectedRoute = useMemo(() => {
    const routes = analysis?.routes || [];
    return routes.find((r) => r.route_id === selectedRouteId) || routes[0] || null;
  }, [analysis, selectedRouteId]);

  const handleFormChange = (field, value) => {
    setFormValues((prev) => ({ ...prev, [field]: value }));
  };

  const handleSwapLocations = () => {
    setFormValues((prev) => ({
      ...prev,
      origin: prev.destination,
      destination: prev.origin,
    }));
  };

  const handleSelectRoute = (routeId) => {
    setSelectedRouteId(routeId);
    const route = analysis?.routes?.find((r) => r.route_id === routeId);
    setSelectedCheckpointIndex(pickInitialCheckpointIndex(route));
  };

  const handleSubmit = async (event) => {
    event.preventDefault();
    setErrorMessage("");

    const parsedDeparture = new Date(formValues.departureTime);
    if (Number.isNaN(parsedDeparture.getTime())) {
      setErrorMessage("Please enter a valid departure date and time.");
      return;
    }

    const loadWeight = Number(formValues.loadWeightLb);
    if (Number.isNaN(loadWeight) || loadWeight < 0) {
      setErrorMessage("Truck load weight must be a non-negative number.");
      return;
    }

    setIsLoading(true);
    try {
      const result = await analyzeRoutes({
        origin: formValues.origin.trim(),
        destination: formValues.destination.trim(),
        departure_time: parsedDeparture.toISOString(),
        load_weight_lb: loadWeight,
        checkpoint_interval: Number(formValues.checkpointInterval),
      });

      setAnalysis(result);
      const bestId =
        result.recommended_route_id || result.routes?.[0]?.route_id || null;
      setSelectedRouteId(bestId);
      const bestRoute =
        result.routes?.find((r) => r.route_id === bestId) || result.routes?.[0];
      setSelectedCheckpointIndex(pickInitialCheckpointIndex(bestRoute));
      setTimeMode("eta");
      setForecastHour(0);
      setMobileMenuOpen(false);

      if (result.analysis_id) {
        const url = new URL(window.location.href);
        url.searchParams.set("analysis", String(result.analysis_id));
        window.history.replaceState({}, "", url.toString());
      }
    } catch (err) {
      setErrorMessage(extractApiErrorMessage(err));
      setMobileMenuOpen(false);
    } finally {
      setIsLoading(false);
    }
  };

  const headerSubtitle = analysis
    ? `${analysis.trip.origin.display_name} → ${analysis.trip.destination.display_name}`
    : "Corridor Weather & Risk Intelligence";

  return (
    <DashboardLayout
      headerSubtitle={headerSubtitle}
      backendStatus={backendStatus}
      mobileMenuOpen={mobileMenuOpen}
      onMobileMenuOpenChange={setMobileMenuOpen}
      sidebarContent={
        <>
          <TripForm
            formValues={formValues}
            onChange={handleFormChange}
            onSwap={handleSwapLocations}
            onSubmit={handleSubmit}
            isLoading={isLoading}
            checkpointIntervals={appConfig.checkpoint_intervals}
          />
          <RiskLegend compact />
        </>
      }
    >
      {errorMessage && (
        <div
          role="alert"
          className="flex items-start gap-2.5 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800 shadow-xs"
        >
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-red-600" />
          <div className="flex-1">
            <span className="font-semibold">Analysis Error: </span>
            {errorMessage}
          </div>
        </div>
      )}

      {isLoading && (
        <div className="flex items-center gap-3 rounded-xl border border-sky-200 bg-sky-50 px-4 py-3 text-sm text-sky-900 shadow-xs">
          <span className="h-4 w-4 animate-spin rounded-full border-2 border-sky-600 border-t-transparent" />
          <span>
            Generating 3 route alternatives, interpolating checkpoints, and
            evaluating 48-hour corridor weather forecasts...
          </span>
        </div>
      )}

      <RouteMap
        analysis={analysis}
        selectedRouteId={selectedRoute?.route_id}
        onSelectRoute={handleSelectRoute}
        selectedCheckpointIndex={selectedCheckpointIndex}
        onSelectCheckpoint={setSelectedCheckpointIndex}
        timeMode={timeMode}
        forecastHour={forecastHour}
        showHeatmap={showHeatmap}
        heatmapMetric={heatmapMetric}
      />

      {analysis ? (
        <>
          <div className="grid gap-4 xl:grid-cols-2">
            <ForecastSlider
              timeMode={timeMode}
              onTimeModeChange={setTimeMode}
              forecastHour={forecastHour}
              onForecastHourChange={setForecastHour}
              forecastTimestamps={analysis.forecast_timestamps}
              maxHours={appConfig.weather_forecast_hours || 48}
            />
            <WeatherHeatmap
              showHeatmap={showHeatmap}
              onToggleHeatmap={() => setShowHeatmap((prev) => !prev)}
              metric={heatmapMetric}
              onMetricChange={setHeatmapMetric}
              routes={analysis.routes}
              timeMode={timeMode}
              forecastHour={forecastHour}
            />
          </div>

          <RouteSummary analysis={analysis} />

          <RouteComparison
            routes={analysis.routes}
            selectedRouteId={selectedRoute?.route_id}
            onSelectRoute={handleSelectRoute}
          />

          <CheckpointDetails
            route={selectedRoute}
            selectedCheckpointIndex={selectedCheckpointIndex}
            onSelectCheckpoint={setSelectedCheckpointIndex}
            timeMode={timeMode}
            forecastHour={forecastHour}
            forecastTimestamps={analysis.forecast_timestamps}
          />
        </>
      ) : (
        <div className="rounded-xl border border-dashed border-slate-300 bg-white p-8 text-center shadow-xs">
          <div className="mx-auto flex h-11 w-11 items-center justify-center rounded-full bg-slate-100 text-slate-600">
            <Compass className="h-5 w-5" />
          </div>
          <h3 className="mt-3 text-sm font-semibold text-slate-900">
            No Route Analysis Loaded Yet
          </h3>
          <p className="mx-auto mt-1 max-w-lg text-xs leading-relaxed text-slate-500">
            Enter an origin, destination, departure time, and truck load weight
            in the sidebar to compare three live route alternatives, inspect
            weather checkpoints, and scrub the 48-hour corridor heatmap.
          </p>
          <button
            type="button"
            onClick={() => setMobileMenuOpen(true)}
            className="mt-4 inline-flex items-center gap-2 rounded-lg bg-sky-500 px-4 py-2 text-xs font-semibold text-slate-950 shadow-xs hover:bg-sky-400 lg:hidden"
          >
            Open Trip Planner
          </button>
        </div>
      )}
    </DashboardLayout>
  );
}
