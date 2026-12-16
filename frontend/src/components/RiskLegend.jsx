import { Info } from "lucide-react";
import { RISK_STYLES } from "../utils/riskUtils";

const LEGEND_ITEMS = [
  {
    level: "Low",
    rule: "Wind <25 mph · Rain <0.10 in/hr · Snow <0.5 in/hr",
  },
  {
    level: "Moderate",
    rule: "Wind 25–34 · Rain 0.10–0.24 · Snow 0.5–0.9 in/hr",
  },
  {
    level: "High",
    rule: "Wind 35–44 · Rain 0.25–0.49 · Snow 1.0–1.9 in/hr",
  },
  {
    level: "Severe",
    rule: "Wind 45–54 · Rain 0.50–1.00 · Snow 2.0–3.0 in/hr",
  },
  {
    level: "No Travel",
    rule: "Wind ≥55 mph · Rain >1.00 · Snow >3.0 in/hr",
  },
  {
    level: "Unknown",
    rule: "Missing forecast data (never treated as Low)",
  },
];

export default function RiskLegend({ compact = false }) {
  return (
    <div
      className={
        compact
          ? "rounded-xl border border-slate-800 bg-slate-900/70 p-3.5 text-slate-200"
          : "rounded-xl border border-slate-200 bg-white p-4 shadow-sm"
      }
    >
      <div className="mb-2.5 flex items-center justify-between">
        <h3
          className={`text-xs font-semibold uppercase tracking-wider ${
            compact ? "text-slate-300" : "text-slate-600"
          }`}
        >
          Weather Risk Legend
        </h3>
        <Info className={`h-3.5 w-3.5 ${compact ? "text-slate-400" : "text-slate-400"}`} />
      </div>

      <ul className="space-y-1.5">
        {LEGEND_ITEMS.map((item) => {
          const style = RISK_STYLES[item.level];
          return (
            <li key={item.level} className="flex items-start gap-2 text-xs">
              <span
                className="mt-1 h-2.5 w-2.5 shrink-0 rounded-full ring-1 ring-white/30"
                style={{ backgroundColor: style.color }}
              />
              <div className="min-w-0 leading-tight">
                <span
                  className={`font-semibold ${
                    compact ? "text-slate-100" : "text-slate-800"
                  }`}
                >
                  {item.level}
                </span>
                <p
                  className={`text-[11px] ${
                    compact ? "text-slate-400" : "text-slate-500"
                  }`}
                >
                  {item.rule}
                </p>
              </div>
            </li>
          );
        })}
      </ul>

      <div
        className={`mt-3 border-t pt-2.5 text-[11px] leading-relaxed ${
          compact
            ? "border-slate-800 text-slate-400"
            : "border-slate-100 text-slate-500"
        }`}
      >
        <span className={`font-semibold ${compact ? "text-amber-300" : "text-slate-700"}`}>
          Load Rules:
        </span>{" "}
        Wind 35–44 mph &gt;40,000 lb → Severe; Wind 45–54 mph &gt;30,000 lb → No Travel.
      </div>
    </div>
  );
}
