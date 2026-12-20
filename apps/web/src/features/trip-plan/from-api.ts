import type {
  CorridorWeather,
  RiskLevelName,
  TripRoute,
  TripPlan as TripPlanResponse,
} from "@/api/generated/model";
import type { WeatherField } from "@/features/heatmap/types";
import { RiskLevel } from "@/features/risk/risk";

import type { Place, PlannedRoute, RoutePoint, TripPlan } from "./trip-plan";

const LEVELS: Record<RiskLevelName, RiskLevel> = {
  low: RiskLevel.Low,
  moderate: RiskLevel.Moderate,
  high: RiskLevel.High,
  severe: RiskLevel.Severe,
  no_travel: RiskLevel.NoTravel,
};

/** Turns the API's plan into what the interface draws. */
export function toTripPlan(
  response: TripPlanResponse,
  names: { origin: string; destination: string },
  loadWeight: number,
): TripPlan {
  const { sources, routes, recommendation, assumptions } = response;
  const origin: Place = {
    name: names.origin,
    lat: response.originLat,
    lon: response.originLon,
    timeZone: response.departureTimeZone,
  };
  const destination: Place = {
    name: names.destination,
    lat: response.destinationLat,
    lon: response.destinationLon,
    timeZone: response.arrivalTimeZone,
  };
  const indexOf = (id: string) => routes.findIndex((route) => route.id === id);
  return {
    origin,
    destination,
    departure: response.departure,
    loadWeight,
    routes: routes.map((route) => toRoute(route, response.departure)),
    recommendation: {
      outcome: recommendation.outcome,
      ranking: recommendation.ranking.map(indexOf),
      decidedBy: recommendation.decidedBy,
    },
    routeSource: sources.routeSource,
    weatherSource: sources.weatherSource,
    assumptions,
  };
}

function toRoute(route: TripRoute, departure: string): PlannedRoute {
  const { low, moderate, high, severe, noTravel, unknown } = route.milesByLevel;
  return {
    miles: route.miles,
    seconds: route.travelSeconds,
    arrival: route.arrival,
    points: timePoints(route, Date.parse(departure)),
    checkpoints: route.checkpoints.map(({ riskLevel, ...checkpoint }) => ({
      ...checkpoint,
      level: riskLevel === null ? null : LEVELS[riskLevel],
    })),
    milesByLevel: { 0: low, 1: moderate, 2: high, 3: severe, 4: noTravel },
    unknownMiles: unknown,
    averageRisk: route.averageRisk,
  };
}

/**
 * Gives each point of the line a driving time, from the Checkpoints' ETAs, so the truck on the
 * map passes each Checkpoint exactly at its ETA.
 */
function timePoints({ geometry, checkpoints, miles }: TripRoute, departure: number): RoutePoint[] {
  const distances = [0];
  for (let i = 1; i < geometry.length; i++) {
    distances.push(distances[i - 1]! + milesBetween(geometry[i - 1]!, geometry[i]!));
  }
  // The line is simplified, so it measures slightly short of the real Route.
  const stretch = miles / (distances.at(-1) || 1);
  const secondsAt = checkpoints.map(({ eta }) => (Date.parse(eta) - departure) / 1000);

  let next = 1;
  return geometry.map(([lon, lat], i) => {
    const along = distances[i]! * stretch;
    while (next < checkpoints.length - 1 && checkpoints[next]!.milesFromStart < along) next++;
    const from = checkpoints[next - 1]!.milesFromStart;
    const to = checkpoints[next]!.milesFromStart;
    const share = Math.min(1, Math.max(0, (along - from) / (to - from)));
    const seconds = secondsAt[next - 1]! + (secondsAt[next]! - secondsAt[next - 1]!) * share;
    return { lon: lon!, lat: lat!, seconds };
  });
}

/** Treats the ground as flat, which is accurate enough between neighbouring points. */
function milesBetween(a: readonly number[], b: readonly number[]): number {
  const toRadians = Math.PI / 180;
  const north = (b[1]! - a[1]!) * toRadians;
  const east = (b[0]! - a[0]!) * toRadians * Math.cos(((a[1]! + b[1]!) / 2) * toRadians);
  return 3958.8 * Math.hypot(north, east);
}

export function toWeatherField(response: CorridorWeather): WeatherField {
  const { points, windMph, rainInPerHr, snowInPerHr } = response;
  const pack = (hours: (number | null)[][]) =>
    Float32Array.from(hours.flat(), (value) => value ?? Number.NaN);
  return {
    samples: points.map(([lon, lat]) => [lon!, lat!]),
    hours: windMph.length,
    values: { wind: pack(windMph), rain: pack(rainInPerHr), snow: pack(snowInPerHr) },
  };
}
