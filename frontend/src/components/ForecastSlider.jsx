import { Clock, Compass, Minus, Plus } from "lucide-react";
import { formatDateTimeShort } from "../utils/riskUtils";

export default function ForecastSlider({
  timeMode,
  onTimeModeChange,
  forecastHour,
  onForecastHourChange,
  forecastTimestamps = [],
  maxHours = 48,
}) {
  const activeTimestamp = forecastTimestamps[forecastHour] || null;

  const stepHour = (delta) => {
    const next = Math.max(0, Math.min(maxHours, forecastHour + delta));
    onTimeModeChange("forecast");
    onForecastHourChange(next);
  };

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-slate-900 text-sky-400">
            <Clock className="h-4 w-4" />
          </div>
          <div>
            <h3 className="text-sm font-semibold text-slate-900">
              Corridor Forecast Timeline (0–{maxHours}h)
            </h3>
            <p className="text-xs text-slate-500">
              {timeMode === "eta"
                ? "Showing weather at each checkpoint's truck arrival ETA"
                : `Forecast snapshot: T+${forecastHour}h (${formatDateTimeShort(activeTimestamp)})`}
            </p>
          </div>
        </div>

        <div className="inline-flex rounded-lg border border-slate-200 bg-slate-100 p-0.5">
          <button
            type="button"
            onClick={() => onTimeModeChange("eta")}
            className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-semibold transition ${
              timeMode === "eta"
                ? "bg-slate-900 text-white shadow-sm"
                : "text-slate-600 hover:text-slate-900"
            }`}
          >
            <Compass className="h-3.5 w-3.5" />
            Arrival ETA
          </button>
          <button
            type="button"
            onClick={() => onTimeModeChange("forecast")}
            className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-semibold transition ${
              timeMode === "forecast"
                ? "bg-slate-900 text-white shadow-sm"
                : "text-slate-600 hover:text-slate-900"
            }`}
          >
            <Clock className="h-3.5 w-3.5" />
            0–{maxHours}h Slider
          </button>
        </div>
      </div>

      <div className="mt-3.5 flex items-center gap-3">
        <button
          type="button"
          onClick={() => stepHour(-1)}
          disabled={timeMode === "forecast" && forecastHour <= 0}
          aria-label="Previous forecast hour"
          className="rounded-lg border border-slate-200 bg-slate-50 p-1.5 text-slate-700 transition hover:bg-slate-100 disabled:opacity-40"
        >
          <Minus className="h-3.5 w-3.5" />
        </button>

        <div className="flex-1">
          <input
            type="range"
            min={0}
            max={maxHours}
            step={1}
            value={forecastHour}
            aria-label="Forecast hour offset"
            onChange={(event) => {
              onTimeModeChange("forecast");
              onForecastHourChange(Number(event.target.value));
            }}
            className="h-2 w-full cursor-pointer appearance-none rounded-lg bg-slate-200 accent-sky-600"
          />
          <div className="mt-1 flex justify-between gap-2 text-[11px] font-medium text-slate-400">
            <span>
              <span className="sm:hidden">0h</span>
              <span className="hidden sm:inline">0h (Departure)</span>
            </span>
            <span>+12h</span>
            <span>+24h</span>
            <span>+36h</span>
            <span>+{maxHours}h</span>
          </div>
        </div>

        <button
          type="button"
          onClick={() => stepHour(1)}
          disabled={timeMode === "forecast" && forecastHour >= maxHours}
          aria-label="Next forecast hour"
          className="rounded-lg border border-slate-200 bg-slate-50 p-1.5 text-slate-700 transition hover:bg-slate-100 disabled:opacity-40"
        >
          <Plus className="h-3.5 w-3.5" />
        </button>

        <div className="min-w-[68px] rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-center">
          <span className="block text-[10px] font-semibold uppercase text-slate-400">
            Offset
          </span>
          <span className="text-xs font-bold text-slate-900">+{forecastHour}h</span>
        </div>
      </div>
    </div>
  );
}
