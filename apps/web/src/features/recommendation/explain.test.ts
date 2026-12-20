import { describe, expect, it } from "vitest";

import type { PlannedRoute, Recommendation, TripPlan } from "@/features/trip-plan/trip-plan";

import { explain } from "./explain";

function route(milesByLevel: Partial<PlannedRoute["milesByLevel"]>, hours = 10): PlannedRoute {
  return {
    miles: 500,
    seconds: hours * 3600,
    arrival: "2026-12-22T01:00:00Z",
    points: [],
    checkpoints: [],
    milesByLevel: { 0: 0, 1: 0, 2: 0, 3: 0, 4: 0, ...milesByLevel },
    unknownMiles: 0,
    averageRisk: 0.5,
  };
}

function plan(routes: PlannedRoute[], recommendation: Recommendation): TripPlan {
  const place = { name: "Denver, CO", lat: 39.7, lon: -105, timeZone: "America/Denver" };
  return {
    origin: place,
    destination: place,
    departure: "2026-12-21T15:00:00Z",
    loadWeight: 30_000,
    routes,
    recommendation,
    routeSource: "demo",
    weatherSource: "simulated",
    assumptions: {
      grossWeightLb: 65_000,
      emptyTruckWeightLb: 35_000,
      speedMph: 55,
      restBreaksIncluded: false,
    },
  };
}

describe("explain", () => {
  it("names the measure that decided, and the runner-up", () => {
    const { title, reason } = explain(
      plan([route({ 3: 125 }), route({}, 12)], {
        outcome: "recommended",
        ranking: [1, 0],
        decidedBy: "severe_miles",
      }),
    );
    expect(title).toBe("Take Route B");
    expect(reason).toBe("It has no Severe miles, against 125 on Route A.");
  });

  it("says how much time is saved when the risk is equal", () => {
    const { reason } = explain(
      plan([route({}), route({}, 12.5)], {
        outcome: "recommended",
        ranking: [0, 1],
        decidedBy: "travel_time",
      }),
    );
    expect(reason).toBe("The weather risk is the same, and it is 2 h 30 min faster than Route B.");
  });

  it("says why the fastest route lost, even when another came second", () => {
    const { reason } = explain(
      plan([route({ 4: 125 }, 18), route({}, 20), route({}, 21)], {
        outcome: "recommended",
        ranking: [1, 2, 0],
        decidedBy: "travel_time",
      }),
    );
    expect(reason).toContain("Route A is 2 h faster, but has 125 No Travel miles.");
  });

  it("never tells the driver to take a least-bad route", () => {
    const { title, reason } = explain(
      plan([route({ 4: 20 }), route({ 4: 50 })], {
        outcome: "least_bad",
        ranking: [0, 1],
        decidedBy: "no_travel_miles",
      }),
    );
    expect(title).toBe("Don't travel any of these routes");
    expect(reason).toContain("Route A is the least bad: it has 20 No Travel miles, against 50");
  });

  it("shows a decimal when two distances would round to the same number", () => {
    const { reason } = explain(
      plan([route({ 4: 87.6 }), route({ 4: 88.1 })], {
        outcome: "least_bad",
        ranking: [0, 1],
        decidedBy: "no_travel_miles",
      }),
    );
    expect(reason).toContain("it has 87.6 No Travel miles, against 88.1 on Route B");
  });

  it("withholds when weather is missing", () => {
    const { title } = explain(
      plan([route({})], { outcome: "withheld", ranking: [], decidedBy: null }),
    );
    expect(title).toBe("No recommendation yet");
  });
});
