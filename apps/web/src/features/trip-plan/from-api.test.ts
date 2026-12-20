import { describe, expect, it } from "vitest";

import type { CorridorWeather, TripPlan } from "@/api/generated/model";
import { truckPosition } from "@/features/map/progress";

import { toTripPlan, toWeatherField } from "./from-api";

const checkpoint = {
  timeZone: "America/Denver",
  checkpointMiles: 50,
  weather: null,
  riskLevel: null,
  causes: [],
  loadRuleApplied: false,
};

/** Due north for about 138 miles. The second half takes twice as long as the first. */
const RESPONSE: TripPlan = {
  sources: { routeSource: "live", weatherSource: "live", scenario: null },
  originLat: 39,
  originLon: -105,
  destinationLat: 41,
  destinationLon: -105,
  departure: "2026-12-21T15:00:00Z",
  departureTimeZone: "America/Denver",
  corridorSignature: "signed",
  arrivalTimeZone: "America/Denver",
  routes: [
    {
      id: "route-1",
      miles: 140,
      travelSeconds: 10_800,
      arrival: "2026-12-21T18:00:00Z",
      averageRisk: null,
      milesByLevel: { low: 0, moderate: 0, high: 0, severe: 0, noTravel: 0, unknown: 140 },
      geometry: [
        [-105, 39],
        [-105, 39.5],
        [-105, 40],
        [-105, 41],
      ],
      checkpoints: [
        { ...checkpoint, lat: 39, lon: -105, milesFromStart: 0, eta: "2026-12-21T15:00:00Z" },
        { ...checkpoint, lat: 40, lon: -105, milesFromStart: 70, eta: "2026-12-21T16:00:00Z" },
        { ...checkpoint, lat: 41, lon: -105, milesFromStart: 140, eta: "2026-12-21T18:00:00Z" },
      ],
    },
  ],
  recommendation: { outcome: "withheld", bestRouteId: null, ranking: [], decidedBy: null },
  assumptions: {
    grossWeightLb: 65_000,
    emptyTruckWeightLb: 35_000,
    speedMph: 65,
    restBreaksIncluded: false,
  },
  corridorPoints: "39,-105",
};

describe("toTripPlan", () => {
  const { routes } = toTripPlan(RESPONSE, { origin: "A", destination: "B" }, 30_000);
  const latitudeAt = (hour: number) => truckPosition(routes[0]!, hour)[1];

  it("puts the truck at each checkpoint at its ETA", () => {
    expect(latitudeAt(0)).toBe(39);
    expect(latitudeAt(1)).toBeCloseTo(40, 2);
    expect(latitudeAt(3)).toBe(41);
  });

  it("follows the pace of each stretch between checkpoints", () => {
    expect(latitudeAt(0.5)).toBeCloseTo(39.5, 2);
    expect(latitudeAt(2)).toBeCloseTo(40.5, 2);
  });

  it("leaves the truck at the destination after it arrives", () => {
    expect(latitudeAt(48)).toBe(41);
  });

  it("keeps Unknown apart from Low", () => {
    expect(routes[0]!.checkpoints[1]!.level).toBeNull();
    expect(routes[0]!.unknownMiles).toBe(140);
  });
});

describe("toWeatherField", () => {
  it("packs hours one after another and marks gaps as NaN", () => {
    const response: CorridorWeather = {
      weatherSource: "live",
      scenario: null,
      departure: RESPONSE.departure,
      points: [
        [-105, 39],
        [-105, 41],
      ],
      windMph: [
        [1, 2],
        [3, null],
      ],
      gustMph: [],
      rainInPerHr: [
        [0, 0],
        [0, 0],
      ],
      snowInPerHr: [
        [0, 0],
        [0, 0],
      ],
    };
    const field = toWeatherField(response);
    expect(field.hours).toBe(2);
    expect([...field.values.wind]).toEqual([1, 2, 3, Number.NaN]);
  });
});
