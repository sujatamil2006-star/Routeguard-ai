import { AlertTriangle, CheckCircle2, Clock, Route, Scale, ShieldAlert } from "lucide-react";
import { RISK_ORDER, RISK_STYLES, formatDateTimeShort } from "../utils/riskUtils";

export default function RouteSummary({ analysis }) {
  if (!analysis || !analysis.routes?.length) return null;

  const recommended =
    analysis.routes.find((r) => r.route_id === analysis.recommended_route_id) ||
    analysis.routes[0];
  const summary = recommended.risk_summary;
  const finalCheckpoint =
    recommended.checkpoints?.[recommended.checkpoints.length - 1];
  const totalMiles = summary.total_miles || recommended.distance_miles || 1;

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0 flex-1 space-y-1.5">
          <div className="flex flex-wrap items-center gap-2">
            <span
              className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                summary.has_no_travel
                  ? "bg-rose-100 text-rose-800"
                  : "bg-emerald-100 text-emerald-800"
              }`}
            >
              {summary.has_no_travel ? (
                <ShieldAlert className="h-3.5 w-3.5" />
              ) : (
                <CheckCircle2 className="h-3.5 w-3.5" />
              )}
              {summary.has_no_travel ? "Travel Not Advised" : "Recommended Route"}
            </span>
            <span className="text-xs font-medium text-slate-400">
              Analysis #{analysis.analysis_id}
            </span>
          </div>

          <h2 className="text-lg font-bold text-slate-900">
            {recommended.name}
          </h2>
          <p className="text-sm leading-relaxed text-slate-600">
            {analysis.selection_reason}
          </p>
        </div>

        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          <div className="rounded-lg border border-slate-100 bg-slate-50 px-3 py-2">
            <div className="flex items-center gap-1 text-[11px] font-medium text-slate-500">
              <Route className="h-3.5 w-3.5 text-sky-600" />
              Distance
            </div>
            <div className="mt-0.5 text-sm font-bold text-slate-900">
              {recommended.distance_miles.toFixed(1)} mi
            </div>
          </div>

          <div className="rounded-lg border border-slate-100 bg-slate-50 px-3 py-2">
            <div className="flex items-center gap-1 text-[11px] font-medium text-slate-500">
              <Clock className="h-3.5 w-3.5 text-sky-600" />
              Est. Arrival
            </div>
            <div className="mt-0.5 text-sm font-bold text-slate-900">
              {formatDateTimeShort(finalCheckpoint?.eta)}
            </div>
          </div>

          <div className="rounded-lg border border-slate-100 bg-slate-50 px-3 py-2">
            <div className="flex items-center gap-1 text-[11px] font-medium text-slate-500">
              <Scale className="h-3.5 w-3.5 text-sky-600" />
              Cargo Load
            </div>
            <div className="mt-0.5 text-sm font-bold text-slate-900">
              {Number(analysis.trip.load_weight_lb).toLocaleString()} lb
            </div>
          </div>

          <div className="rounded-lg border border-slate-100 bg-slate-50 px-3 py-2">
            <div className="text-[11px] font-medium text-slate-500">
              Weighted Avg Risk
            </div>
            <div className="mt-0.5 text-sm font-bold text-slate-900">
              {summary.weighted_avg_risk !== null
                ? `${summary.weighted_avg_risk.toFixed(2)} / 4.0`
                : "Unavailable"}
            </div>
          </div>
        </div>
      </div>

      {/* Distance-weighted risk miles breakdown bar */}
      <div className="mt-4">
        <div className="mb-1.5 flex items-center justify-between text-xs">
          <span className="font-semibold text-slate-700">
            Distance-Weighted Corridor Exposure
          </span>
          <span className="text-slate-500">
            Duration: {summary.duration_formatted} · Interval:{" "}
            {analysis.trip.checkpoint_interval_miles} mi
          </span>
        </div>

        <div className="flex h-3 w-full overflow-hidden rounded-full bg-slate-100">
          {RISK_ORDER.map((level) => {
            const miles = summary.risk_miles?.[level] || 0;
            if (miles <= 0) return null;
            const pct = (miles / totalMiles) * 100;
            return (
              <div
                key={level}
                style={{
                  width: `${pct}%`,
                  backgroundColor: RISK_STYLES[level].color,
                }}
                title={`${level}: ${miles.toFixed(1)} mi (${pct.toFixed(0)}%)`}
              />
            );
          })}
        </div>

        <div className="mt-2 flex flex-wrap gap-3 text-xs text-slate-600">
          {RISK_ORDER.map((level) => {
            const miles = summary.risk_miles?.[level] || 0;
            if (miles <= 0) return null;
            return (
              <span key={level} className="inline-flex items-center gap-1.5">
                <span
                  className="h-2.5 w-2.5 rounded-full"
                  style={{ backgroundColor: RISK_STYLES[level].color }}
                />
                <span className="font-medium text-slate-800">{level}:</span>{" "}
                {miles.toFixed(1)} mi
              </span>
            );
          })}
        </div>
      </div>

      {analysis.limitations?.length > 0 && (
        <div className="mt-4 flex items-start gap-2 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-[11px] text-slate-600">
          <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-600" />
          <div className="space-y-0.5">
            {analysis.limitations.map((note, idx) => (
              <p key={idx}>{note}</p>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
