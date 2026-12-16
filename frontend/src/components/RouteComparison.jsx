import { Award, Clock, MapPin, Shield } from "lucide-react";
import {
  RISK_ORDER,
  RISK_STYLES,
  formatDateTimeShort,
  getRiskStyle,
  getRouteColor,
} from "../utils/riskUtils";

export default function RouteComparison({
  routes = [],
  selectedRouteId,
  onSelectRoute,
}) {
  if (!routes.length) return null;

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
      <div className="mb-3 flex items-center justify-between">
        <div>
          <h3 className="text-sm font-semibold text-slate-900">
            Route Alternatives Comparison
          </h3>
          <p className="text-xs text-slate-500">
            Ranked by fewest Severe miles, High miles, weighted average risk, and
            travel time.
          </p>
        </div>
        <span className="shrink-0 whitespace-nowrap rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-semibold text-slate-700">
          {routes.length} Route{routes.length === 1 ? "" : "s"}
        </span>
      </div>

      <div className="grid gap-3 md:grid-cols-3">
        {routes.map((route, idx) => {
          const isSelected = route.route_id === selectedRouteId;
          const summary = route.risk_summary;
          const routeColor = getRouteColor(route, idx);
          const maxRiskStyle = getRiskStyle(summary.max_risk);
          const finalCheckpoint =
            route.checkpoints?.[route.checkpoints.length - 1];
          const totalMiles = summary.total_miles || route.distance_miles || 1;

          return (
            <button
              key={route.route_id}
              type="button"
              onClick={() => onSelectRoute(route.route_id)}
              className={`flex flex-col justify-between rounded-xl border p-4 text-left transition ${
                isSelected
                  ? "border-slate-900 bg-slate-50/80 ring-2 ring-slate-900/10"
                  : "border-slate-200 bg-white hover:border-slate-300 hover:bg-slate-50/50"
              }`}
            >
              <div>
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span
                      className="h-3 w-3 shrink-0 rounded-full"
                      style={{ backgroundColor: routeColor }}
                    />
                    <span className="text-sm font-bold text-slate-900">
                      {route.name}
                    </span>
                  </div>

                  {route.is_recommended ? (
                    <span className="inline-flex shrink-0 items-center gap-1 rounded-full bg-emerald-100 px-2 py-0.5 text-[11px] font-semibold text-emerald-800">
                      <Award className="h-3 w-3" />
                      #1 Recommended
                    </span>
                  ) : (
                    <span className="shrink-0 rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-semibold text-slate-600">
                      Rank #{route.rank}
                    </span>
                  )}
                </div>

                <div className="mt-3 grid grid-cols-2 gap-2 text-xs">
                  <div className="flex items-center gap-1.5 text-slate-600">
                    <MapPin className="h-3.5 w-3.5 text-slate-400" />
                    <span className="font-semibold text-slate-900">
                      {route.distance_miles.toFixed(1)} mi
                    </span>
                  </div>
                  <div className="flex items-center gap-1.5 text-slate-600">
                    <Clock className="h-3.5 w-3.5 text-slate-400" />
                    <span className="font-semibold text-slate-900">
                      {summary.duration_formatted}
                    </span>
                  </div>
                </div>

                <div className="mt-1.5 text-[11px] text-slate-500">
                  ETA: {formatDateTimeShort(finalCheckpoint?.eta)}
                </div>

                <div className="mt-3 grid grid-cols-3 gap-1.5 rounded-lg border border-slate-100 bg-white p-2 text-center">
                  <div>
                    <span className="block text-[10px] font-medium text-slate-400">
                      Severe
                    </span>
                    <span className="text-xs font-bold text-red-600">
                      {summary.severe_miles.toFixed(1)} mi
                    </span>
                  </div>
                  <div>
                    <span className="block text-[10px] font-medium text-slate-400">
                      High
                    </span>
                    <span className="text-xs font-bold text-orange-600">
                      {summary.high_miles.toFixed(1)} mi
                    </span>
                  </div>
                  <div>
                    <span className="block text-[10px] font-medium text-slate-400">
                      Avg Risk
                    </span>
                    <span className="text-xs font-bold text-slate-900">
                      {summary.weighted_avg_risk !== null
                        ? summary.weighted_avg_risk.toFixed(2)
                        : "N/A"}
                    </span>
                  </div>
                </div>
              </div>

              <div className="mt-3">
                <div className="mb-1.5 flex items-center justify-between text-[11px]">
                  <span className="inline-flex items-center gap-1 text-slate-500">
                    <Shield className="h-3 w-3" />
                    Peak Risk:
                  </span>
                  <span
                    className={`rounded-full border px-2 py-0.5 font-semibold ${maxRiskStyle.bgClass} ${maxRiskStyle.textClass} ${maxRiskStyle.borderClass}`}
                  >
                    {summary.max_risk}
                  </span>
                </div>

                <div className="flex h-2 w-full overflow-hidden rounded-full bg-slate-100">
                  {RISK_ORDER.map((level) => {
                    const miles = summary.risk_miles?.[level] || 0;
                    if (miles <= 0) return null;
                    return (
                      <div
                        key={level}
                        style={{
                          width: `${(miles / totalMiles) * 100}%`,
                          backgroundColor: RISK_STYLES[level].color,
                        }}
                      />
                    );
                  })}
                </div>
              </div>
            </button>
          );
        })}
      </div>
    </div>
  );
}
