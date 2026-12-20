import type { Page, Route } from "@playwright/test";

import type {
  ApiError,
  CorridorWeather,
  PlaceSuggestions,
  SimulationOptions,
  TripPlan,
  TripRoute,
} from "../src/api/generated/model";

const DEPARTURE = Date.parse("2026-12-23T14:00:00Z");
const PLACES: PlaceSuggestions["places"] = [
  { id: "1", label: "Chicago, IL", lat: 41.88, lon: -87.63, timeZone: "America/Chicago" },
  { id: "2", label: "Denver, CO", lat: 39.74, lon: -104.99, timeZone: "America/Denver" },
];
const SIMULATION: SimulationOptions = {
  demoTrips: [],
  scenarios: [{ id: "crosswind", name: "Crosswind", description: "Strong wind." }],
};
const OTHER_LEVELS = { low: 0, moderate: 0, high: 0, severe: 0, noTravel: 0, unknown: 0 };

/** Made-up answers in the API's own types, so a change to the API breaks the build. */
export class FakeApi {
  /** The query of every request, by endpoint. */
  readonly requests: Record<string, URLSearchParams[]> = {
    "trip-plan": [],
    "corridor-weather": [],
  };
  failure: ApiError | null = null;
  hasGap = false;

  static async on(page: Page): Promise<FakeApi> {
    const api = new FakeApi();
    // The last matching handler wins, so anything not handled below is blocked.
    await page.route(
      (url) => url.hostname !== "localhost",
      (route) => route.abort(),
    );
    await page.route("https://tiles.openfreemap.org/styles/*", (route) =>
      route.fulfill({ json: { version: 8, sources: {}, layers: [] } }),
    );
    await page.route(
      (url) => url.pathname.startsWith("/api/"),
      (route) => api.#answer(route),
    );
    return api;
  }

  async #answer(route: Route): Promise<void> {
    const url = new URL(route.request().url());
    const endpoint = url.pathname.replace("/api/", "");
    this.requests[endpoint]?.push(url.searchParams);
    if (endpoint === "places") {
      const text = url.searchParams.get("text")!.toLowerCase();
      const places = PLACES.filter(({ label }) => label.toLowerCase().startsWith(text));
      return route.fulfill({ json: { places } satisfies PlaceSuggestions });
    }
    if (endpoint === "simulation") return route.fulfill({ json: SIMULATION });
    if (endpoint === "corridor-weather") return route.fulfill({ json: this.#corridor() });
    if (endpoint !== "trip-plan") return route.fulfill({ status: 404 });
    if (this.failure) return route.fulfill({ status: 502, json: this.failure });
    return route.fulfill({ json: this.#plan(Number(url.searchParams.get("loadWeightLb"))) });
  }

  /** The fastest Route is windy in the middle. The second is calm. */
  #plan(load: number): TripPlan {
    const windy = load > 30_000 ? "noTravel" : "severe";
    const routes = [this.#route(0, 15, windy), this.#route(1, 16.5, "low")];
    return {
      sources: { routeSource: "live", weatherSource: "live", scenario: null },
      originLat: 41.88,
      originLon: -87.63,
      destinationLat: 39.74,
      destinationLon: -104.99,
      departure: new Date(DEPARTURE).toISOString(),
      departureTimeZone: "America/Chicago",
      arrivalTimeZone: "America/Denver",
      routes,
      recommendation: this.hasGap
        ? { outcome: "withheld", bestRouteId: null, ranking: [], decidedBy: null }
        : {
            outcome: "recommended",
            bestRouteId: "route-2",
            ranking: ["route-2", "route-1"],
            decidedBy: windy === "noTravel" ? "no_travel_miles" : "severe_miles",
          },
      assumptions: {
        grossWeightLb: load + 35_000,
        emptyTruckWeightLb: 35_000,
        speedMph: 65,
        restBreaksIncluded: false,
      },
      corridorPoints: "41.9,-87.6",
      corridorSignature: "signed",
    };
  }

  #route(index: number, hours: number, middle: "low" | "severe" | "noTravel"): TripRoute {
    const arrival = new Date(DEPARTURE + hours * 3_600_000).toISOString();
    const at = (share: number): [number, number] => [
      -87.63 - 17.36 * share,
      41.88 - 2.14 * share - index * 2 * Math.sin(Math.PI * share),
    ];
    const isUnknown = this.hasGap && index === 0;
    const level = middle === "noTravel" ? "no_travel" : middle;
    return {
      id: `route-${index + 1}`,
      miles: 1000,
      travelSeconds: hours * 3600,
      arrival,
      averageRisk: isUnknown ? null : 0,
      milesByLevel: { ...OTHER_LEVELS, low: 500, ...(isUnknown ? { unknown: 500 } : {}) },
      ...(!isUnknown && {
        milesByLevel: {
          ...OTHER_LEVELS,
          low: middle === "low" ? 1000 : 500,
          ...(middle !== "low" && { [middle]: 500 }),
        },
      }),
      geometry: [0, 0.25, 0.5, 0.75, 1].map(at),
      checkpoints: [0, 0.5, 1].map((share) => ({
        lat: at(share)[1],
        lon: at(share)[0],
        milesFromStart: share * 1000,
        eta: new Date(DEPARTURE + share * hours * 3_600_000).toISOString(),
        timeZone: share === 1 ? "America/Denver" : "America/Chicago",
        checkpointMiles: share === 0.5 ? 500 : 250,
        weather:
          isUnknown && share === 0.5
            ? null
            : {
                windMph: share === 0.5 && middle !== "low" ? 48 : 24.6,
                gustMph: 60,
                rainInPerHr: 0,
                snowInPerHr: 0,
              },
        riskLevel: share !== 0.5 ? "low" : isUnknown ? null : level,
        causes: share === 0.5 && middle !== "low" && !isUnknown ? ["wind"] : [],
        loadRuleApplied: share === 0.5 && middle === "noTravel",
      })),
    };
  }

  #corridor(): CorridorWeather {
    const points = [
      [-87.6, 41.9],
      [-96, 41],
      [-96, 38.5],
      [-105, 39.7],
    ];
    const every = (value: number | null) =>
      Array.from({ length: 49 }, () => points.map((_, i) => (i === 1 ? value : 0)));
    return {
      weatherSource: "live",
      scenario: null,
      departure: new Date(DEPARTURE).toISOString(),
      points,
      windMph: every(this.hasGap ? null : 48),
      gustMph: every(null),
      rainInPerHr: every(0),
      snowInPerHr: every(0),
    };
  }
}
