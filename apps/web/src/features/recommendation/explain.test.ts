import { describe, expect, it } from "vitest";

import type { PlannedRoute, Recommendation, TripPlan } from "@/features/trip-plan/trip-plan";

import { explain } from "./explain";

function route(
  milesByLevel: Partial<PlannedRoute["milesByLevel"]>,
  hours = 10,
  averageRisk = 0.5,
): PlannedRoute {
  return {
    miles: 500,
    seconds: hours * 3600,
    arrival: "2026-12-22T01:00:00Z",
    points: [],
    checkpoints: [],
    milesByLevel: { 0: 0, 1: 0, 2: 0, 3: 0, 4: 0, ...milesByLevel },
    unknownMiles: 0,
    averageRisk,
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
      plan([route({ 4: 20 }, 10, 0.4), route({ 4: 50 }, 10, 0.9)], {
        outcome: "least_bad",
        ranking: [0, 1],
        decidedBy: "average_risk",
      }),
    );
    expect(title).toBe("Don't travel any of these routes");
    expect(reason).toBe(
      "Every route has No Travel weather. Route A is the least bad: its average risk is 0.40 out of 4, against 0.90 on Route B. Consider a different departure time.",
    );
  });

  it("says why the least-bad route may have more No Travel miles", () => {
    const { reason } = explain(
      plan(
        [
          route({ 3: 225, 4: 87.7 }, 18, 1.58),
          route({ 3: 150, 4: 87.8 }, 20, 1.49),
          route({ 4: 98.4 }, 21, 1.05),
        ],
        { outcome: "least_bad", ranking: [2, 1, 0], decidedBy: "average_risk" },
      ),
    );
    expect(reason).toContain(
      "Route C is the least bad: its average risk is 1.05 out of 4, against 1.49 on Route B. It has 98 No Travel miles, against 88 on Route A, but is less dangerous overall.",
    );
  });

  it("says that time decided between equally risky blocked routes", () => {
    const { reason } = explain(
      plan([route({ 4: 20 }, 10), route({ 4: 20 }, 12)], {
        outcome: "least_bad",
        ranking: [0, 1],
        decidedBy: "travel_time",
      }),
    );
    expect(reason).toContain("its average risk is the same as on Route B, and it is 2 h faster.");
  });

  it.each([
    [1.051, 1.0542, "1.051 out of 4, against 1.054"],
    [1.05, 1.05, "very slightly lower than on Route B"],
  ])("never shows two average risks as equal when they decided: %d, %d", (ours, theirs, text) => {
    const { reason } = explain(
      plan([route({}, 10, ours), route({}, 10, theirs)], {
        outcome: "recommended",
        ranking: [0, 1],
        decidedBy: "average_risk",
      }),
    );
    expect(reason).toContain(text);
  });

  it("shows a decimal when two distances would round to the same number", () => {
    const { reason } = explain(
      plan([route({ 3: 87.6 }), route({ 3: 88.1 })], {
        outcome: "recommended",
        ranking: [0, 1],
        decidedBy: "severe_miles",
      }),
    );
    expect(reason).toContain("It has 87.6 Severe miles, against 88.1 on Route B");
  });

  it("withholds when weather is missing", () => {
    const { title } = explain(
      plan([route({})], { outcome: "withheld", ranking: [], decidedBy: null }),
    );
    expect(title).toBe("No recommendation yet");
  });
});
