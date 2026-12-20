import {
  AttributionControl,
  type GeoJSONSource,
  LngLatBounds,
  Map as MapLibreMap,
  Marker,
  NavigationControl,
  Popup,
  setWorkerUrl,
} from "maplibre-gl";
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url";

import { HeatmapOverlay } from "@/features/heatmap/overlay";
import type { View } from "@/features/heatmap/paint";
import type { HeatmapLayer, LonLat, WeatherField } from "@/features/heatmap/types";
import { RISK_COLOURS, UNKNOWN_COLOUR } from "@/features/risk/colours";
import { routeLetter } from "@/features/risk/labels";
import { RiskLevel } from "@/features/risk/risk";
import type { ForecastClock } from "@/features/timeline/clock";
import type { TripPlan } from "@/features/trip-plan/trip-plan";
import { prefersStillness } from "@/shared/motion";

import { moveIntoView } from "./keep-clear";
import { addLevelIcons, iconName } from "./level-icons";
import { checkpointPopup } from "./popup";
import { truckPosition } from "./progress";

// MapLibre looks for its worker beside its own file, which bundling moves.
setWorkerUrl(workerUrl);

const STYLE_URL = "https://tiles.openfreemap.org/styles/positron";
const UNITED_STATES: [[number, number], [number, number]] = [
  [-125, 24],
  [-66.5, 49.5],
];
const INK = "#14212b";

const ROUTES = "routes";
const CHECKPOINTS = "checkpoints";
const FIRST_LAYER = "route-casing";

/**
 * Everything drawn on the map. It is plain MapLibre rather than React, because the heatmap
 * and the trucks change every animation frame while the slider moves.
 */
export class TripMap {
  readonly #map: MapLibreMap;
  readonly #clock: ForecastClock;
  readonly #ready: Promise<void>;
  readonly #stopFrames: () => void;
  readonly #legend: () => HTMLElement | null;
  #heatmap: HeatmapOverlay | null = null;
  #attribution: AttributionControl | null = null;
  #popup: Popup | null = null;
  #plan: TripPlan | null = null;
  #selected = 0;
  #trucks: Marker[] = [];
  #ends: Marker[] = [];
  #layer: HeatmapLayer = "risk";
  #destroyed = false;

  constructor(
    container: HTMLElement,
    clock: ForecastClock,
    {
      legend,
      onSelectRoute,
      onBroken,
    }: {
      legend: () => HTMLElement | null;
      onSelectRoute: (index: number) => void;
      onBroken: (isBroken: boolean) => void;
    },
  ) {
    this.#legend = legend;
    this.#clock = clock;
    this.#map = new MapLibreMap({
      container,
      style: STYLE_URL,
      bounds: UNITED_STATES,
      attributionControl: false,
      dragRotate: false,
      pitchWithRotate: false,
      cooperativeGestures: window.matchMedia("(pointer: coarse)").matches,
    });
    this.#map.touchZoomRotate.disableRotation();
    this.#map.addControl(new NavigationControl({ showCompass: false }), "top-right");
    this.#credit([]);

    let loaded = false;
    this.#ready = new Promise((resolve) => {
      this.#map.once("load", () => {
        loaded = true;
        // An early error, such as one lost tile, did not stop the map after all.
        if (!this.#destroyed) onBroken(false);
        if (!this.#destroyed) this.#addLayers(onSelectRoute);
        resolve();
      });
    });
    this.#map.on("error", () => {
      // A single missing tile is harmless. Without the style there is no map at all.
      if (!loaded) onBroken(true);
    });
    this.#stopFrames = clock.subscribeToFrames(() => this.#drawMoment());
  }

  async showTrip(plan: TripPlan | null, selected: number): Promise<void> {
    await this.#ready;
    if (this.#destroyed) return;
    const hadPlan = this.#plan !== null;
    this.#plan = plan;
    this.#selected = selected;
    this.#popup?.remove();
    this.#heatmap!.clear();
    this.#drawRoutes();
    this.#placeMarkers();
    this.#credit(plan ? creditsFor(plan) : []);
    // The slider below the map comes and goes with the trip, and changes the map's height.
    this.#map.resize();
    if (!plan) {
      if (hadPlan) {
        this.#map.fitBounds(UNITED_STATES, { duration: prefersStillness() ? 0 : 700 });
      }
      return;
    }
    const bounds = new LngLatBounds();
    for (const route of plan.routes) {
      for (const { lon, lat } of route.points) bounds.extend([lon, lat]);
    }
    const narrow = this.#map.getContainer().clientWidth < 640;
    this.#map.fitBounds(bounds, {
      padding: narrow
        ? { top: 96, right: 28, bottom: 64, left: 28 }
        : { top: 90, right: 70, bottom: 70, left: 70 },
      duration: prefersStillness() ? 0 : 700,
    });
  }

  async selectRoute(index: number): Promise<void> {
    await this.#ready;
    if (this.#destroyed || index === this.#selected) return;
    this.#selected = index;
    this.#popup?.remove();
    this.#drawRoutes();
    this.#styleTrucks();
  }

  /** Resolves once the heatmap is on screen. */
  async showWeather(field: WeatherField): Promise<void> {
    await this.#ready;
    if (this.#destroyed || !this.#plan) return;
    const routes = this.#plan.routes.map((route) =>
      route.points.map(({ lon, lat }): LonLat => [lon, lat]),
    );
    await this.#heatmap!.show(field, routes, () => this.#view());
  }

  async setLayer(layer: HeatmapLayer): Promise<void> {
    this.#layer = layer;
    await this.#ready;
    if (!this.#destroyed) this.#heatmap!.paint(this.#view());
  }

  async openCheckpoint(index: number): Promise<void> {
    await this.#ready;
    const checkpoint = this.#plan?.routes[this.#selected]?.checkpoints[index];
    if (this.#destroyed || !checkpoint) return;
    this.#popup?.remove();
    // Always above its Checkpoint, so that moving the map cannot turn it over.
    this.#popup = new Popup({
      anchor: "bottom",
      maxWidth: "none",
      offset: 12,
      focusAfterOpen: false,
    })
      .setLngLat([checkpoint.lon, checkpoint.lat])
      .setDOMContent(checkpointPopup(checkpoint, this.#plan!.weatherSource === "simulated"))
      .addTo(this.#map);
    // The map may still be moving to a new trip.
    if (this.#map.isMoving()) this.#map.once("moveend", () => this.keepPopupClear());
    else this.keepPopupClear();
  }

  /** Moves the map only as far as needed to show the open popup in full, if there is one. */
  keepPopupClear(): void {
    const legend = this.#legend();
    if (this.#destroyed || !this.#popup?.isOpen() || !legend) return;
    const container = this.#map.getContainer();
    const boxOf = (selector: string) => container.querySelector(selector)!.getBoundingClientRect();
    const popup = this.#popup.getElement().getBoundingClientRect();
    const { left, top, right } = container.getBoundingClientRect();
    const [x, y] = moveIntoView(
      // The Checkpoint itself is just below the popup.
      { left: popup.left, top: popup.top, right: popup.right, bottom: popup.bottom + 16 },
      { left, top, right, bottom: boxOf(".maplibregl-ctrl-attrib").top },
      legend.getBoundingClientRect(),
      boxOf(".maplibregl-ctrl-group"),
    );
    if (x === 0 && y === 0) return;
    this.#map.panBy([-x, -y], { duration: prefersStillness() ? 0 : 300 });
  }

  destroy(): void {
    this.#destroyed = true;
    this.#stopFrames();
    this.#map.remove();
  }

  #view(): View {
    return {
      layer: this.#layer,
      hour: this.#clock.shown,
      loadWeight: this.#plan?.loadWeight ?? 0,
    };
  }

  #drawMoment(): void {
    this.#heatmap?.paint(this.#view());
    this.#trucks.forEach((truck, index) => {
      truck.setLngLat(truckPosition(this.#plan!.routes[index]!, this.#clock.shown));
    });
  }

  #drawRoutes(): void {
    const routes = this.#plan?.routes ?? [];
    this.#map.getSource<GeoJSONSource>(ROUTES)!.setData({
      type: "FeatureCollection",
      features: routes.map((route, index) => ({
        type: "Feature",
        properties: { index, selected: index === this.#selected },
        geometry: {
          type: "LineString",
          coordinates: route.points.map(({ lon, lat }) => [lon, lat]),
        },
      })),
    });
    this.#map.getSource<GeoJSONSource>(CHECKPOINTS)!.setData({
      type: "FeatureCollection",
      features: routes.flatMap((route, routeIndex) =>
        route.checkpoints.map(({ lon, lat, level }, index) => ({
          type: "Feature" as const,
          properties: {
            index,
            routeIndex,
            selected: routeIndex === this.#selected,
            level: level ?? -1,
            icon: iconName(level),
            colour: level === null ? UNKNOWN_COLOUR : RISK_COLOURS[level],
            // Where icons would collide, the more dangerous one stays.
            order: level === null ? -5 : -level,
          },
          geometry: { type: "Point" as const, coordinates: [lon, lat] },
        })),
      ),
    });
  }

  #placeMarkers(): void {
    for (const marker of [...this.#trucks, ...this.#ends]) marker.remove();
    this.#trucks = [];
    this.#ends = [];
    const plan = this.#plan;
    if (!plan) return;
    const middle = (plan.origin.lon + plan.destination.lon) / 2;
    this.#ends = [plan.origin, plan.destination].map(({ name, lon, lat }) => {
      const node = document.createElement("div");
      node.className =
        "pointer-events-none rounded-md bg-card px-1.5 py-0.5 text-xs font-semibold text-foreground shadow-sm ring-1 ring-border";
      node.textContent = name;
      // Each label grows towards the middle of the map, so the edge never cuts it off.
      const isWest = lon < middle;
      return new Marker({
        element: node,
        anchor: isWest ? "top-left" : "top-right",
        offset: [isWest ? -14 : 14, 16],
      })
        .setLngLat([lon, lat])
        .addTo(this.#map);
    });
    this.#trucks = plan.routes.map((route, index) => {
      const node = document.createElement("div");
      node.textContent = routeLetter(index);
      // The cards and the checkpoint table say the same thing in words.
      node.ariaHidden = "true";
      return new Marker({ element: node })
        .setLngLat(truckPosition(route, this.#clock.shown))
        .addTo(this.#map);
    });
    this.#styleTrucks();
  }

  #styleTrucks(): void {
    this.#trucks.forEach((truck, index) => {
      const node = truck.getElement();
      const isSelected = index === this.#selected;
      node.dataset["selected"] = String(isSelected);
      node.classList.add("truck-marker");
      node.style.zIndex = isSelected ? "2" : "1";
    });
  }

  /** Every source shown must be credited, and they differ between live and simulated trips. */
  #credit(credits: string[]): void {
    if (this.#attribution) this.#map.removeControl(this.#attribution);
    this.#attribution = new AttributionControl({ compact: false, customAttribution: credits });
    this.#map.addControl(this.#attribution, "bottom-right");
  }

  #addLayers(onSelectRoute: (index: number) => void): void {
    const map = this.#map;
    const empty = { type: "FeatureCollection" as const, features: [] };
    addLevelIcons(map);
    map.addSource(ROUTES, { type: "geojson", data: empty });
    map.addSource(CHECKPOINTS, { type: "geojson", data: empty });

    // Place names stay readable above the heatmap and the routes.
    const firstLabel = map.getStyle().layers.find((layer) => layer.type === "symbol")?.id;
    const line = { "line-cap": "round", "line-join": "round" } as const;
    map.addLayer(
      {
        id: FIRST_LAYER,
        type: "line",
        source: ROUTES,
        layout: { ...line, "line-sort-key": ["case", ["get", "selected"], 1, 0] },
        paint: {
          "line-color": "#ffffff",
          "line-width": ["case", ["get", "selected"], 8, 5],
          "line-opacity": 0.9,
        },
      },
      firstLabel,
    );
    map.addLayer(
      {
        id: "route-line",
        type: "line",
        source: ROUTES,
        layout: { ...line, "line-sort-key": ["case", ["get", "selected"], 1, 0] },
        paint: {
          "line-color": ["case", ["get", "selected"], INK, "#6b7a84"],
          "line-width": ["case", ["get", "selected"], 4, 2.5],
        },
      },
      firstLabel,
    );
    // Wide and invisible, so a finger can hit a thin line. It is below the Checkpoints,
    // because the topmost layer gets the click.
    map.addLayer({
      id: "route-target",
      type: "line",
      source: ROUTES,
      paint: { "line-width": 22, "line-opacity": 0 },
    });
    map.addLayer({
      id: "checkpoint-dots",
      type: "circle",
      source: CHECKPOINTS,
      layout: { "circle-sort-key": ["-", 0, ["get", "order"]] },
      paint: {
        "circle-color": ["get", "colour"],
        // On a coast-to-coast trip the dots would otherwise merge and hide the route.
        "circle-radius": [
          "interpolate",
          ["linear"],
          ["zoom"],
          3.5,
          ["case", ["get", "selected"], 2.5, 1.75],
          5.5,
          ["case", ["get", "selected"], 5, 3.5],
        ],
        "circle-stroke-color": "#ffffff",
        "circle-stroke-width": ["interpolate", ["linear"], ["zoom"], 3.5, 0, 5.5, 1.25],
      },
    });
    map.addLayer({
      id: "checkpoint-icons",
      type: "symbol",
      source: CHECKPOINTS,
      // Low stays a plain dot, so the letters point at trouble.
      filter: ["all", ["get", "selected"], ["!=", ["get", "level"], Number(RiskLevel.Low)]],
      layout: {
        "icon-image": ["get", "icon"],
        "icon-padding": 0,
        "symbol-sort-key": ["get", "order"],
      },
    });
    this.#heatmap = new HeatmapOverlay(map, FIRST_LAYER);

    const targets = ["checkpoint-icons", "checkpoint-dots", "route-target"];
    map.on("click", ({ point }) => {
      const reach = 6;
      const [hit] = map.queryRenderedFeatures(
        [
          [point.x - reach, point.y - reach],
          [point.x + reach, point.y + reach],
        ],
        { layers: targets },
      );
      if (!hit) return;
      const { index, routeIndex } = hit.properties as { index: number; routeIndex?: number };
      const route = routeIndex ?? index;
      if (route !== this.#selected) {
        onSelectRoute(route);
        void this.selectRoute(route);
      }
      if (routeIndex !== undefined) void this.openCheckpoint(index);
    });
    for (const target of targets) {
      map.on("mouseenter", target, () => (map.getCanvas().style.cursor = "pointer"));
      map.on("mouseleave", target, () => (map.getCanvas().style.cursor = ""));
    }
  }
}

const link = (href: string, text: string): string =>
  `<a href="${href}" target="_blank" rel="noreferrer">${text}</a>`;

function creditsFor({ routeSource, weatherSource }: TripPlan): string[] {
  return [
    routeSource === "live"
      ? link("https://www.tomtom.com/", "Routes © TomTom")
      : "Illustrative routes: US Census Bureau",
    weatherSource === "live"
      ? link("https://open-meteo.com/", "Weather data by Open-Meteo.com")
      : "Simulated weather",
  ];
}
