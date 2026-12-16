import { Flame, Wind, CloudRain } from "lucide-react";
import { getCheckpointSnapshot } from "../utils/riskUtils";

const HEATMAP_METRICS = [
  { id: "risk", label: "Overall Risk", icon: Flame },
  { id: "wind", label: "Wind (mph)", icon: Wind },
  { id: "precip", label: "Precip (in/hr)", icon: CloudRain },
];

export default function WeatherHeatmap({
  showHeatmap,
  onToggleHeatmap,
  metric,
  onMetricChange,
  routes = [],
  timeMode,
  forecastHour,
}) {
  let maxWind = 0;
  let maxPrecip = 0;
  let highOrWorseCount = 0;

  for (const route of routes) {
    for (const cp of route.checkpoints || []) {
      const snap = getCheckpointSnapshot(cp, timeMode, forecastHour);
      if (!snap) continue;
      if ((snap.wind_mph ?? 0) > maxWind) maxWind = snap.wind_mph;
      const precip = (snap.rain_in_hr ?? 0) + (snap.snow_in_hr ?? 0);
      if (precip > maxPrecip) maxPrecip = precip;
      if (["High", "Severe", "No Travel"].includes(snap.overall_risk)) {
        highOrWorseCount += 1;
      }
    }
  }

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-amber-50 text-amber-600">
            <Flame className="h-4 w-4" />
          </div>
          <div>
            <h3 className="text-sm font-semibold text-slate-900">
              Corridor Weather Heatmap
            </h3>
            <p className="text-xs text-slate-500">
              Peak wind {maxWind.toFixed(1)} mph · Peak precip {maxPrecip.toFixed(2)} in/hr ·{" "}
              {highOrWorseCount} elevated checkpoint{highOrWorseCount === 1 ? "" : "s"}
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex rounded-lg border border-slate-200 bg-slate-100 p-0.5">
            {HEATMAP_METRICS.map((item) => {
              const Icon = item.icon;
              const active = metric === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => onMetricChange(item.id)}
                  className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 text-xs font-semibold transition ${
                    active
                      ? "bg-white text-slate-900 shadow-sm"
                      : "text-slate-600 hover:text-slate-900"
                  }`}
                >
                  <Icon className="h-3.5 w-3.5" />
                  {item.label}
                </button>
              );
            })}
          </div>

          <button
            type="button"
            onClick={onToggleHeatmap}
            className={`rounded-lg border px-3 py-1.5 text-xs font-semibold transition ${
              showHeatmap
                ? "border-emerald-200 bg-emerald-50 text-emerald-700 hover:bg-emerald-100"
                : "border-slate-200 bg-slate-50 text-slate-600 hover:bg-slate-100"
            }`}
          >
            {showHeatmap ? "Heatmap On" : "Heatmap Off"}
          </button>
        </div>
      </div>

      <div className="mt-3 flex items-center gap-2 text-[11px] text-slate-500">
        <span>Calm / Low</span>
        <div
          className="h-2 flex-1 rounded-full"
          style={{
            background:
              "linear-gradient(90deg, rgba(22,163,74,0.65) 0%, rgba(234,179,8,0.8) 35%, rgba(234,88,12,0.9) 65%, rgba(220,38,38,0.95) 85%, rgba(127,29,29,1) 100%)",
          }}
        />
        <span>Severe / No Travel</span>
      </div>
    </div>
  );
}
