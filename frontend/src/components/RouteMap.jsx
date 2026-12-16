import { useEffect, useMemo, useRef, useState } from "react";
import {
  LngLatBounds,
  Map as MapLibreMap,
  Marker,
  NavigationControl,
  Popup,
  setWorkerUrl,
} from "maplibre-gl";
import maplibreWorkerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?url";
import { Maximize2, Layers } from "lucide-react";

setWorkerUrl(maplibreWorkerUrl);
import {
  buildHeatmapGeoJson,
  formatDateTimeShort,
  getCheckpointSnapshot,
  getRiskStyle,
  getRouteColor,
} from "../utils/riskUtils";

const BASE_MAP_STYLE = {
  version: 8,
  sources: {
    "osm-tiles": {
      type: "raster",
      tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
      tileSize: 256,
      attribution: "&copy; OpenStreetMap contributors",
    },
  },
  layers: [
    {
      id: "osm-tiles-layer",
      type: "raster",
      source: "osm-tiles",
      minzoom: 0,
      maxzoom: 19,
      paint: {
        "raster-saturation": -0.3,
        "raster-brightness-min": 0.08,
        "raster-contrast": -0.05,
      },
    },
  ],
};

function buildRoutesGeoJson(routes = []) {
  return {
    type: "FeatureCollection",
    features: routes.map((route, idx) => ({
      type: "Feature",
      geometry: {
        type: "LineString",
        coordinates: route.coordinates || [],
      },
      properties: {
        route_id: route.route_id,
        name: route.name,
        color: getRouteColor(route, idx),
      },
    })),
  };
}

function buildCheckpointsGeoJson(
  route,
  timeMode,
  forecastHour,
  selectedCheckpointIndex
) {
  const checkpoints = route?.checkpoints || [];
  return {
    type: "FeatureCollection",
    features: checkpoints.map((cp) => {
      const snap = getCheckpointSnapshot(cp, timeMode, forecastHour);
      const risk = snap?.overall_risk || "Unknown";
      const style = getRiskStyle(risk);
      return {
        type: "Feature",
        geometry: {
          type: "Point",
          coordinates: [cp.lon, cp.lat],
        },
        properties: {
          index: cp.index,
          mile_marker: cp.mile_marker,
          overall_risk: risk,
          color: style.color,
          is_selected: cp.index === selectedCheckpointIndex,
        },
      };
    }),
  };
}

function createPinElement(label, bgColor) {
  const el = document.createElement("div");
  el.style.width = "28px";
  el.style.height = "28px";
  el.style.borderRadius = "9999px";
  el.style.backgroundColor = bgColor;
  el.style.border = "2.5px solid #ffffff";
  el.style.boxShadow = "0 4px 10px rgba(15, 23, 42, 0.35)";
  el.style.color = "#ffffff";
  el.style.fontSize = "12px";
  el.style.fontWeight = "700";
  el.style.display = "flex";
  el.style.alignItems = "center";
  el.style.justifyContent = "center";
  el.style.cursor = "pointer";
  el.textContent = label;
  return el;
}

function buildPopupElement(checkpoint, snapshot, timeMode, forecastHour) {
  const container = document.createElement("div");
  container.className = "min-w-[210px] space-y-1.5 text-xs text-slate-700";

  const header = document.createElement("div");
  header.className = "flex items-center justify-between gap-2 border-b border-slate-100 pb-1.5";

  const title = document.createElement("span");
  title.className = "font-bold text-slate-900";
  const tag = checkpoint.is_origin
    ? "Origin"
    : checkpoint.is_destination
      ? "Destination"
      : `Mile ${checkpoint.mile_marker}`;
  title.textContent = tag;

  const badge = document.createElement("span");
  const riskStyle = getRiskStyle(snapshot.overall_risk);
  badge.className = "rounded-full px-2 py-0.5 text-[11px] font-bold text-white";
  badge.style.backgroundColor = riskStyle.color;
  badge.textContent = snapshot.overall_risk;

  header.appendChild(title);
  header.appendChild(badge);
  container.appendChild(header);

  const timeLine = document.createElement("div");
  timeLine.className = "text-[11px] text-slate-500";
  timeLine.textContent =
    timeMode === "forecast"
      ? `Forecast offset: T+${forecastHour}h`
      : `ETA: ${formatDateTimeShort(checkpoint.eta)}`;
  container.appendChild(timeLine);

  const metrics = [
    ["Wind", snapshot.wind_mph != null ? `${snapshot.wind_mph.toFixed(1)} mph` : "Unavailable"],
    ["Rain", snapshot.rain_in_hr != null ? `${snapshot.rain_in_hr.toFixed(2)} in/hr` : "Unavailable"],
    ["Snow", snapshot.snow_in_hr != null ? `${snapshot.snow_in_hr.toFixed(2)} in/hr` : "Unavailable"],
    ["Temp", snapshot.temp_f != null ? `${snapshot.temp_f.toFixed(0)} °F` : "Unavailable"],
  ];

  const grid = document.createElement("div");
  grid.className = "grid grid-cols-2 gap-x-3 gap-y-1 pt-0.5";
  for (const [label, val] of metrics) {
    const row = document.createElement("div");
    const lSpan = document.createElement("span");
    lSpan.className = "text-slate-400";
    lSpan.textContent = `${label}: `;
    const vSpan = document.createElement("span");
    vSpan.className = "font-semibold text-slate-800";
    vSpan.textContent = val;
    row.appendChild(lSpan);
    row.appendChild(vSpan);
    grid.appendChild(row);
  }
  container.appendChild(grid);

  if (snapshot.load_rule_applied) {
    const rule = document.createElement("div");
    rule.className = "rounded bg-amber-50 px-2 py-1 text-[11px] font-medium text-amber-800";
    rule.textContent = snapshot.load_rule_applied;
    container.appendChild(rule);
  }

  return container;
}

export default function RouteMap({
  analysis,
  selectedRouteId,
  onSelectRoute,
  selectedCheckpointIndex,
  onSelectCheckpoint,
  timeMode,
  forecastHour,
  showHeatmap,
  heatmapMetric,
}) {
  const containerRef = useRef(null);
  const mapRef = useRef(null);
  const popupRef = useRef(null);
  const originMarkerRef = useRef(null);
  const destMarkerRef = useRef(null);
  const [mapReady, setMapReady] = useState(false);

  const routes = useMemo(() => analysis?.routes || [], [analysis]);
  const selectedRoute = useMemo(
    () => routes.find((r) => r.route_id === selectedRouteId) || routes[0] || null,
    [routes, selectedRouteId]
  );

  const routesGeoJson = useMemo(() => buildRoutesGeoJson(routes), [routes]);
  const checkpointsGeoJson = useMemo(
    () =>
      buildCheckpointsGeoJson(
        selectedRoute,
        timeMode,
        forecastHour,
        selectedCheckpointIndex
      ),
    [selectedRoute, timeMode, forecastHour, selectedCheckpointIndex]
  );
  const heatmapGeoJson = useMemo(
    () => buildHeatmapGeoJson(routes, timeMode, forecastHour, heatmapMetric),
    [routes, timeMode, forecastHour, heatmapMetric]
  );

  // Keep latest callbacks accessible inside MapLibre event handlers
  const callbacksRef = useRef({ onSelectRoute, onSelectCheckpoint });
  useEffect(() => {
    callbacksRef.current = { onSelectRoute, onSelectCheckpoint };
  }, [onSelectRoute, onSelectCheckpoint]);

  const fitBoundsToRoutes = (targetRoutes = routes) => {
    const map = mapRef.current;
    if (!map || !targetRoutes.length) return;
    const bounds = new LngLatBounds();
    let hasPoint = false;
    for (const r of targetRoutes) {
      for (const coord of r.coordinates || []) {
        bounds.extend(coord);
        hasPoint = true;
      }
    }
    if (hasPoint) {
      map.fitBounds(bounds, { padding: 56, duration: 500, maxZoom: 11 });
    }
  };

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;

    const map = new MapLibreMap({
      container: containerRef.current,
      style: BASE_MAP_STYLE,
      center: [-96.5, 39.5],
      zoom: 3.7,
    });

    map.addControl(new NavigationControl({ showCompass: false }), "top-right");

    map.on("load", () => {
      map.addSource("weather-heatmap-source", {
        type: "geojson",
        data: { type: "FeatureCollection", features: [] },
      });

      map.addSource("routes-source", {
        type: "geojson",
        data: { type: "FeatureCollection", features: [] },
      });

      map.addSource("checkpoints-source", {
        type: "geojson",
        data: { type: "FeatureCollection", features: [] },
      });

      map.addLayer({
        id: "corridor-heatmap",
        type: "heatmap",
        source: "weather-heatmap-source",
        paint: {
          "heatmap-weight": ["get", "intensity"],
          "heatmap-intensity": ["interpolate", ["linear"], ["zoom"], 3, 0.9, 9, 1.8],
          "heatmap-color": [
            "interpolate",
            ["linear"],
            ["heatmap-density"],
            0,
            "rgba(22, 163, 74, 0)",
            0.2,
            "rgba(22, 163, 74, 0.45)",
            0.45,
            "rgba(234, 179, 8, 0.65)",
            0.7,
            "rgba(234, 88, 12, 0.80)",
            0.88,
            "rgba(220, 38, 38, 0.90)",
            1,
            "rgba(127, 29, 29, 0.95)",
          ],
          "heatmap-radius": ["interpolate", ["linear"], ["zoom"], 3, 20, 6, 34, 10, 48],
          "heatmap-opacity": 0.68,
        },
      });

      map.addLayer({
        id: "routes-unselected",
        type: "line",
        source: "routes-source",
        layout: { "line-join": "round", "line-cap": "round" },
        paint: {
          "line-color": ["get", "color"],
          "line-width": 4,
          "line-opacity": 0.45,
        },
      });

      map.addLayer({
        id: "routes-selected-casing",
        type: "line",
        source: "routes-source",
        layout: { "line-join": "round", "line-cap": "round" },
        paint: {
          "line-color": "#ffffff",
          "line-width": 9,
          "line-opacity": 0.9,
        },
      });

      map.addLayer({
        id: "routes-selected",
        type: "line",
        source: "routes-source",
        layout: { "line-join": "round", "line-cap": "round" },
        paint: {
          "line-color": ["get", "color"],
          "line-width": 5.5,
          "line-opacity": 0.95,
        },
      });

      map.addLayer({
        id: "checkpoints-circles",
        type: "circle",
        source: "checkpoints-source",
        paint: {
          "circle-radius": [
            "case",
            ["boolean", ["get", "is_selected"], false],
            9.5,
            6.5,
          ],
          "circle-color": ["get", "color"],
          "circle-stroke-color": [
            "case",
            ["boolean", ["get", "is_selected"], false],
            "#0f172a",
            "#ffffff",
          ],
          "circle-stroke-width": [
            "case",
            ["boolean", ["get", "is_selected"], false],
            3,
            2,
          ],
        },
      });

      map.on("click", "routes-unselected", (e) => {
        const routeId = e.features?.[0]?.properties?.route_id;
        if (routeId) {
          callbacksRef.current.onSelectRoute(routeId);
        }
      });

      map.on("click", "checkpoints-circles", (e) => {
        const idx = e.features?.[0]?.properties?.index;
        if (idx !== undefined && idx !== null) {
          callbacksRef.current.onSelectCheckpoint(Number(idx));
        }
      });

      for (const layerId of ["routes-unselected", "checkpoints-circles"]) {
        map.on("mouseenter", layerId, () => {
          map.getCanvas().style.cursor = "pointer";
        });
        map.on("mouseleave", layerId, () => {
          map.getCanvas().style.cursor = "";
        });
      }

      setMapReady(true);
    });

    const resizeObserver = new ResizeObserver(() => {
      map.resize();
    });
    resizeObserver.observe(containerRef.current);

    mapRef.current = map;

    return () => {
      resizeObserver.disconnect();
      if (popupRef.current) popupRef.current.remove();
      if (originMarkerRef.current) originMarkerRef.current.remove();
      if (destMarkerRef.current) destMarkerRef.current.remove();
      map.remove();
      mapRef.current = null;
      setMapReady(false);
    };
  }, []);

  // Sync GeoJSON data sources and route filters whenever data or selection updates
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady) return;

    map.getSource("routes-source")?.setData(routesGeoJson);
    map.getSource("checkpoints-source")?.setData(checkpointsGeoJson);
    map.getSource("weather-heatmap-source")?.setData(heatmapGeoJson);

    const activeId = selectedRoute?.route_id || "";
    map.setFilter("routes-unselected", ["!=", ["get", "route_id"], activeId]);
    map.setFilter("routes-selected-casing", ["==", ["get", "route_id"], activeId]);
    map.setFilter("routes-selected", ["==", ["get", "route_id"], activeId]);

    map.setLayoutProperty(
      "corridor-heatmap",
      "visibility",
      showHeatmap ? "visible" : "none"
    );
  }, [
    mapReady,
    routesGeoJson,
    checkpointsGeoJson,
    heatmapGeoJson,
    selectedRoute,
    showHeatmap,
  ]);

  // Sync origin/destination markers and auto-fit bounds when analysis updates
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady) return;

    if (originMarkerRef.current) {
      originMarkerRef.current.remove();
      originMarkerRef.current = null;
    }
    if (destMarkerRef.current) {
      destMarkerRef.current.remove();
      destMarkerRef.current = null;
    }

    const origin = analysis?.trip?.origin;
    const dest = analysis?.trip?.destination;
    if (origin && dest) {
      originMarkerRef.current = new Marker({
        element: createPinElement("O", "#059669"),
      })
        .setLngLat([origin.lon, origin.lat])
        .setPopup(new Popup({ offset: 18 }).setText(`Origin: ${origin.display_name}`))
        .addTo(map);

      destMarkerRef.current = new Marker({
        element: createPinElement("D", "#E11D48"),
      })
        .setLngLat([dest.lon, dest.lat])
        .setPopup(
          new Popup({ offset: 18 }).setText(`Destination: ${dest.display_name}`)
        )
        .addTo(map);
    }

    if (routes.length > 0) {
      fitBoundsToRoutes(routes);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [mapReady, analysis]);

  // Show interactive popup when a checkpoint is selected
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady) return;

    if (popupRef.current) {
      popupRef.current.remove();
      popupRef.current = null;
    }

    if (
      selectedCheckpointIndex === null ||
      selectedCheckpointIndex === undefined ||
      !selectedRoute?.checkpoints?.length
    ) {
      return;
    }

    const cp = selectedRoute.checkpoints.find(
      (c) => c.index === selectedCheckpointIndex
    );
    if (!cp) return;
    const snap = getCheckpointSnapshot(cp, timeMode, forecastHour);
    if (!snap) return;

    const popupNode = buildPopupElement(cp, snap, timeMode, forecastHour);
    popupRef.current = new Popup({ offset: 12, closeOnClick: false, maxWidth: "260px" })
      .setLngLat([cp.lon, cp.lat])
      .setDOMContent(popupNode)
      .addTo(map);
  }, [mapReady, selectedRoute, selectedCheckpointIndex, timeMode, forecastHour]);

  return (
    <div className="relative h-[340px] w-full overflow-hidden rounded-xl border border-slate-200 bg-slate-100 shadow-sm sm:h-[430px] lg:h-[500px]">
      <div ref={containerRef} className="h-full w-full" />

      {routes.length > 0 && (
        <div className="pointer-events-none absolute left-3 top-3 flex flex-wrap items-center gap-2">
          <div className="pointer-events-auto flex items-center gap-2 rounded-lg border border-slate-200/90 bg-white/95 px-3 py-1.5 text-xs font-medium text-slate-700 shadow-sm backdrop-blur">
            <Layers className="h-3.5 w-3.5 text-sky-600" />
            <span>
              {routes.length} Route Alternative{routes.length === 1 ? "" : "s"} ·{" "}
              {selectedRoute?.checkpoints?.length || 0} Checkpoints
            </span>
          </div>

          <button
            type="button"
            onClick={() => fitBoundsToRoutes(routes)}
            className="pointer-events-auto inline-flex items-center gap-1.5 rounded-lg border border-slate-200/90 bg-white/95 px-2.5 py-1.5 text-xs font-semibold text-slate-700 shadow-sm backdrop-blur transition hover:bg-slate-50"
            title="Fit all routes into view"
          >
            <Maximize2 className="h-3.5 w-3.5 text-slate-600" />
            Fit Routes
          </button>
        </div>
      )}

      {!analysis && (
        <div className="pointer-events-none absolute inset-0 flex items-center justify-center bg-slate-900/10 backdrop-blur-[1px]">
          <div className="max-w-sm rounded-xl border border-slate-200 bg-white/95 p-5 text-center shadow-lg">
            <p className="text-sm font-semibold text-slate-900">
              Enter Trip Parameters to Analyze Corridor Risk
            </p>
            <p className="mt-1 text-xs text-slate-500">
              RouteGuard AI generates three real route alternatives, interpolates
              weather checkpoints along each corridor, and recommends the safest
              route for your cargo weight.
            </p>
          </div>
        </div>
      )}
    </div>
  );
}
