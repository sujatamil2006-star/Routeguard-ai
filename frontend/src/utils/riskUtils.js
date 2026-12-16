export const RISK_ORDER = ["Low", "Moderate", "High", "Severe", "No Travel", "Unknown"];

export const RISK_STYLES = {
  Low: {
    label: "Low",
    color: "#16A34A",
    bgClass: "bg-emerald-50",
    textClass: "text-emerald-700",
    borderClass: "border-emerald-200",
    dotClass: "bg-emerald-500",
    barClass: "bg-emerald-500",
  },
  Moderate: {
    label: "Moderate",
    color: "#D97706",
    bgClass: "bg-amber-50",
    textClass: "text-amber-700",
    borderClass: "border-amber-200",
    dotClass: "bg-amber-500",
    barClass: "bg-amber-500",
  },
  High: {
    label: "High",
    color: "#EA580C",
    bgClass: "bg-orange-50",
    textClass: "text-orange-700",
    borderClass: "border-orange-200",
    dotClass: "bg-orange-500",
    barClass: "bg-orange-500",
  },
  Severe: {
    label: "Severe",
    color: "#DC2626",
    bgClass: "bg-red-50",
    textClass: "text-red-700",
    borderClass: "border-red-200",
    dotClass: "bg-red-600",
    barClass: "bg-red-600",
  },
  "No Travel": {
    label: "No Travel",
    color: "#7F1D1D",
    bgClass: "bg-rose-950",
    textClass: "text-rose-100",
    borderClass: "border-rose-800",
    dotClass: "bg-rose-900",
    barClass: "bg-rose-900",
  },
  Unknown: {
    label: "Unknown",
    color: "#64748B",
    bgClass: "bg-slate-100",
    textClass: "text-slate-700",
    borderClass: "border-slate-300",
    dotClass: "bg-slate-500",
    barClass: "bg-slate-400",
  },
};

export const ROUTE_COLORS = [
  "#2563EB", // Route rank 1 / primary blue
  "#0EA5E9", // Route 2 sky blue
  "#6366F1", // Route 3 indigo
];

export const ROUTE_COLOR_BY_ID = {
  route_1: "#2563EB",
  route_2: "#0D9488",
  route_3: "#7C3AED",
};

export function getRouteColor(route, index = 0) {
  if (route?.route_id && ROUTE_COLOR_BY_ID[route.route_id]) {
    return ROUTE_COLOR_BY_ID[route.route_id];
  }
  return ROUTE_COLORS[index % ROUTE_COLORS.length];
}

export function getRiskStyle(riskLevel) {
  return RISK_STYLES[riskLevel] || RISK_STYLES.Unknown;
}

/**
 * Resolve checkpoint weather & risk for either ETA mode ('eta') or a 0-48h forecast offset.
 */
export function getCheckpointSnapshot(checkpoint, timeMode, forecastHourIndex) {
  if (!checkpoint) return null;

  if (timeMode === "forecast" && checkpoint.forecast_48h) {
    const f = checkpoint.forecast_48h;
    const maxIdx = (f.risk_levels?.length || 1) - 1;
    const idx = Math.max(0, Math.min(maxIdx, forecastHourIndex));
    const riskLevel = f.risk_levels?.[idx] ?? "Unknown";
    const riskScore = f.risk_scores?.[idx] ?? null;
    return {
      overall_risk: riskLevel,
      risk_score: riskScore,
      wind_mph: f.wind_mph?.[idx] ?? null,
      rain_in_hr: f.rain_in_hr?.[idx] ?? null,
      snow_in_hr: f.snow_in_hr?.[idx] ?? null,
      temp_f: f.temp_f?.[idx] ?? null,
      weather_missing: riskLevel === "Unknown",
      load_rule_applied: null,
      isForecastOverride: true,
    };
  }

  return {
    overall_risk: checkpoint.overall_risk,
    risk_score: checkpoint.risk_score,
    wind_mph: checkpoint.weather?.wind_mph ?? null,
    rain_in_hr: checkpoint.weather?.rain_in_hr ?? null,
    snow_in_hr: checkpoint.weather?.snow_in_hr ?? null,
    temp_f: checkpoint.weather?.temp_f ?? null,
    weather_missing: Boolean(checkpoint.weather_missing),
    load_rule_applied: checkpoint.load_rule_applied || null,
    isForecastOverride: false,
  };
}

export function formatDateTimeShort(isoString) {
  if (!isoString) return "—";
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) return "—";
  return date.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function formatMetric(value, unit, decimals = 1) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) {
    return "Unavailable";
  }
  return `${Number(value).toFixed(decimals)} ${unit}`;
}

/**
 * Build a GeoJSON FeatureCollection for MapLibre's weather heatmap layer
 * from all route corridor checkpoints at the active ETA or forecast hour.
 */
export function buildHeatmapGeoJson(
  routes = [],
  timeMode = "eta",
  forecastHour = 0,
  metric = "risk"
) {
  const features = [];
  const seenCoords = new Set();

  for (const route of routes) {
    for (const cp of route.checkpoints || []) {
      const coordKey = `${cp.lat.toFixed(3)},${cp.lon.toFixed(3)}`;
      if (seenCoords.has(coordKey)) continue;
      seenCoords.add(coordKey);

      const snap = getCheckpointSnapshot(cp, timeMode, forecastHour);
      if (!snap) continue;

      let intensity = 0;
      if (metric === "wind") {
        const w = snap.wind_mph ?? 0;
        intensity = Math.min(1, Math.max(0.05, w / 60));
      } else if (metric === "precip") {
        const rain = snap.rain_in_hr ?? 0;
        const snow = snap.snow_in_hr ?? 0;
        const combined = Math.max(rain / 1.0, snow / 3.0);
        intensity = Math.min(1, Math.max(0.05, combined));
      } else {
        const score = snap.risk_score ?? 2;
        intensity = Math.min(1, Math.max(0.15, (score + 0.6) / 4.6));
      }

      features.push({
        type: "Feature",
        geometry: {
          type: "Point",
          coordinates: [cp.lon, cp.lat],
        },
        properties: {
          intensity,
          risk: snap.overall_risk,
          wind_mph: snap.wind_mph ?? 0,
        },
      });
    }
  }

  return {
    type: "FeatureCollection",
    features,
  };
}
