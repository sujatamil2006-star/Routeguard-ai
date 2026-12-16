import {
  AlertCircle,
  CloudRain,
  CloudSnow,
  MapPin,
  Thermometer,
  Wind,
} from "lucide-react";
import {
  formatDateTimeShort,
  formatMetric,
  getCheckpointSnapshot,
  getRiskStyle,
} from "../utils/riskUtils";

export default function CheckpointDetails({
  route,
  selectedCheckpointIndex,
  onSelectCheckpoint,
  timeMode,
  forecastHour,
  forecastTimestamps = [],
}) {
  if (!route || !route.checkpoints?.length) return null;

  const checkpoints = route.checkpoints;
  const activeCheckpoint =
    checkpoints.find((cp) => cp.index === selectedCheckpointIndex) ||
    checkpoints[0];
  const snapshot = getCheckpointSnapshot(activeCheckpoint, timeMode, forecastHour);
  const riskStyle = getRiskStyle(snapshot?.overall_risk);

  const activeTimeLabel =
    timeMode === "forecast"
      ? `T+${forecastHour}h (${formatDateTimeShort(forecastTimestamps[forecastHour])})`
      : formatDateTimeShort(activeCheckpoint.eta);

  return (
    <div className="grid min-w-0 gap-4 lg:grid-cols-12">
      {/* Selected Checkpoint Inspector */}
      <div className="min-w-0 rounded-xl border border-slate-200 bg-white p-4 shadow-sm lg:col-span-5">
        <div className="flex items-start justify-between gap-2 border-b border-slate-100 pb-3">
          <div>
            <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
              Selected Checkpoint · {route.name}
            </span>
            <h3 className="mt-0.5 text-base font-bold text-slate-900">
              {activeCheckpoint.is_origin
                ? `Origin (Mile 0)`
                : activeCheckpoint.is_destination
                  ? `Destination (Mile ${activeCheckpoint.mile_marker})`
                  : `Mile ${activeCheckpoint.mile_marker}`}
            </h3>
            <p className="text-xs text-slate-500">
              {timeMode === "forecast" ? "Forecast Time: " : "Arrival ETA: "}
              <span className="font-medium text-slate-700">{activeTimeLabel}</span>
            </p>
          </div>

          <span
            className={`rounded-full border px-2.5 py-1 text-xs font-bold ${riskStyle.bgClass} ${riskStyle.textClass} ${riskStyle.borderClass}`}
          >
            {snapshot?.overall_risk || "Unknown"}
          </span>
        </div>

        {snapshot?.weather_missing && (
          <div className="mt-3 flex items-start gap-2 rounded-lg border border-slate-200 bg-slate-100 px-3 py-2 text-xs text-slate-700">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-slate-500" />
            <span>
              Weather telemetry is unavailable for this timestamp. Classified as{" "}
              <strong>Unknown</strong> (never assumed Low risk).
            </span>
          </div>
        )}

        {snapshot?.load_rule_applied && (
          <div className="mt-3 flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
            <span>{snapshot.load_rule_applied}</span>
          </div>
        )}

        <div className="mt-3 grid grid-cols-2 gap-2.5">
          <div className="rounded-lg border border-slate-100 bg-slate-50 p-3">
            <div className="flex items-center gap-1.5 text-xs text-slate-500">
              <Wind className="h-3.5 w-3.5 text-sky-600" />
              Wind Speed
            </div>
            <div className="mt-1 text-sm font-bold text-slate-900">
              {formatMetric(snapshot?.wind_mph, "mph", 1)}
            </div>
            {timeMode === "eta" && (
              <div className="mt-0.5 text-[11px] text-slate-500">
                Risk: {activeCheckpoint.wind_risk}
              </div>
            )}
          </div>

          <div className="rounded-lg border border-slate-100 bg-slate-50 p-3">
            <div className="flex items-center gap-1.5 text-xs text-slate-500">
              <CloudRain className="h-3.5 w-3.5 text-blue-600" />
              Rainfall
            </div>
            <div className="mt-1 text-sm font-bold text-slate-900">
              {formatMetric(snapshot?.rain_in_hr, "in/hr", 2)}
            </div>
            {timeMode === "eta" && (
              <div className="mt-0.5 text-[11px] text-slate-500">
                Risk: {activeCheckpoint.rain_risk}
              </div>
            )}
          </div>

          <div className="rounded-lg border border-slate-100 bg-slate-50 p-3">
            <div className="flex items-center gap-1.5 text-xs text-slate-500">
              <CloudSnow className="h-3.5 w-3.5 text-indigo-500" />
              Snowfall
            </div>
            <div className="mt-1 text-sm font-bold text-slate-900">
              {formatMetric(snapshot?.snow_in_hr, "in/hr", 2)}
            </div>
            {timeMode === "eta" && (
              <div className="mt-0.5 text-[11px] text-slate-500">
                Risk: {activeCheckpoint.snow_risk}
              </div>
            )}
          </div>

          <div className="rounded-lg border border-slate-100 bg-slate-50 p-3">
            <div className="flex items-center gap-1.5 text-xs text-slate-500">
              <Thermometer className="h-3.5 w-3.5 text-rose-500" />
              Temperature
            </div>
            <div className="mt-1 text-sm font-bold text-slate-900">
              {formatMetric(snapshot?.temp_f, "°F", 0)}
            </div>
            <div className="mt-0.5 text-[11px] text-slate-500">
              Represents {activeCheckpoint.segment_miles.toFixed(1)} mi
            </div>
          </div>
        </div>

        <div className="mt-3 flex items-center gap-1.5 text-[11px] text-slate-400">
          <MapPin className="h-3.5 w-3.5" />
          Coordinates: {activeCheckpoint.lat.toFixed(4)},{" "}
          {activeCheckpoint.lon.toFixed(4)}
        </div>
      </div>

      {/* Scrollable Checkpoint Table */}
      <div className="min-w-0 rounded-xl border border-slate-200 bg-white p-4 shadow-sm lg:col-span-7">
        <div className="mb-3 flex items-center justify-between">
          <div>
            <h3 className="text-sm font-semibold text-slate-900">
              Corridor Checkpoints ({checkpoints.length})
            </h3>
            <p className="text-xs text-slate-500">
              Click any checkpoint row to inspect on the map.
            </p>
          </div>
        </div>

        <div className="max-h-[290px] w-full overflow-x-auto overflow-y-auto rounded-lg border border-slate-100">
          <table className="w-full min-w-[460px] border-collapse text-left text-xs">
            <thead className="sticky top-0 bg-slate-50 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
              <tr>
                <th className="px-3 py-2">Mile</th>
                <th className="px-3 py-2">ETA</th>
                <th className="px-3 py-2">Wind</th>
                <th className="px-3 py-2">Rain</th>
                <th className="px-3 py-2">Snow</th>
                <th className="px-3 py-2">Risk</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {checkpoints.map((cp) => {
                const snap = getCheckpointSnapshot(cp, timeMode, forecastHour);
                const style = getRiskStyle(snap?.overall_risk);
                const isSelected = cp.index === activeCheckpoint.index;
                return (
                  <tr
                    key={cp.index}
                    onClick={() => onSelectCheckpoint(cp.index)}
                    className={`cursor-pointer transition ${
                      isSelected ? "bg-sky-50" : "hover:bg-slate-50"
                    }`}
                  >
                    <td className="px-3 py-2 font-semibold text-slate-900">
                      {cp.is_origin
                        ? "0 (Origin)"
                        : cp.is_destination
                          ? `${cp.mile_marker} (Dest)`
                          : `${cp.mile_marker} mi`}
                    </td>
                    <td className="px-3 py-2 text-slate-600">
                      {formatDateTimeShort(cp.eta)}
                    </td>
                    <td className="px-3 py-2 text-slate-700">
                      {snap?.wind_mph != null ? `${snap.wind_mph.toFixed(1)} mph` : "—"}
                    </td>
                    <td className="px-3 py-2 text-slate-700">
                      {snap?.rain_in_hr != null ? `${snap.rain_in_hr.toFixed(2)} in` : "—"}
                    </td>
                    <td className="px-3 py-2 text-slate-700">
                      {snap?.snow_in_hr != null ? `${snap.snow_in_hr.toFixed(2)} in` : "—"}
                    </td>
                    <td className="px-3 py-2">
                      <span
                        className={`inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 text-[11px] font-semibold ${style.bgClass} ${style.textClass} ${style.borderClass}`}
                      >
                        <span
                          className="h-1.5 w-1.5 rounded-full"
                          style={{ backgroundColor: style.color }}
                        />
                        {snap?.overall_risk || "Unknown"}
                      </span>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
