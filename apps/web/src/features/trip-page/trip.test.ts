import { describe, expect, it } from "vitest";

import { explain } from "@/features/recommendation/explain";
import { isSameTrip, toPlanParams, tripSearchSchema } from "@/features/trip-form/search";
import type { PlannedRoute, Recommendation, TripPlan } from "@/features/trip-plan/trip-plan";
import {
  formatDuration,
  formatLocalTime,
  formatMiles,
  formatRate,
  formatWind,
} from "@/shared/format";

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

describe("tripSearchSchema", () => {
  it("keeps good values and drops bad ones", () => {
    expect(
      tripSearchSchema.parse({ load: 99_999, every: 25, depart: "soon", simulate: "calm" }),
    ).toEqual({ load: undefined, every: 25, depart: undefined, simulate: "calm" });
  });

  it("never pairs a Demo Route with the live forecast", () => {
    expect(tripSearchSchema.parse({ demoTrip: "denver-chicago" }).demoTrip).toBeUndefined();
    expect(tripSearchSchema.parse({ demoTrip: "denver-chicago", simulate: "calm" }).demoTrip).toBe(
      "denver-chicago",
    );
  });
});

describe("format", () => {
  it("shows times on the local clock", () => {
    expect(formatLocalTime("2026-12-21T15:00:00Z", "America/Denver")).toBe(
      "Mon, Dec 21, 8:00 AM MST",
    );
  });

  it("rounds durations without showing 60 minutes", () => {
    expect(formatDuration(3599)).toBe("1 h");
    expect(formatDuration(5400)).toBe("1 h 30 min");
  });

  it("never rounds a small distance down to nothing", () => {
    expect(formatMiles(0.4)).toBe("<1 mi");
    expect(formatMiles(1234)).toBe("1,234 mi");
  });
});

describe("toPlanParams", () => {
  const complete = tripSearchSchema.parse({
    from: "Denver, CO",
    fromAt: "39.74,-104.99",
    to: "Chicago, IL",
    toAt: "41.88,-87.63",
    depart: "2026-12-21T08:00",
    load: 32_000,
  });

  it("asks for a live trip by its coordinates", () => {
    expect(toPlanParams(complete)).toEqual({
      originLat: 39.74,
      originLon: -104.99,
      destinationLat: 41.88,
      destinationLon: -87.63,
      departure: "2026-12-21T08:00",
      loadWeightLb: 32_000,
      spacingMiles: 25,
    });
  });

  it("waits until every input is there", () => {
    expect(toPlanParams({ ...complete, toAt: undefined })).toBeNull();
    expect(toPlanParams({ ...complete, load: undefined })).toBeNull();
    expect(toPlanParams({ ...complete, load: 0 })).not.toBeNull();
  });
});

describe("readings near a limit", () => {
  it("keeps enough decimals to agree with the level", () => {
    expect(formatWind(24.6)).toBe("24.6 mph");
    expect(formatWind(24.96)).toBe("24.96 mph");
    expect(formatWind(25.4)).toBe("25 mph");
    expect(formatWind(12.4)).toBe("12 mph");
    expect(formatRate("rain", 0.0984)).toBe("0.098 in/hr");
    expect(formatRate("rain", 1.004)).toBe("1.004 in/hr");
    expect(formatRate("snow", 0.0984)).toBe("0.10 in/hr");
  });
});

describe("a load in the URL", () => {
  const load = (value: unknown) => tripSearchSchema.parse({ load: value }).load;
  it("treats a blank as missing, not as an empty trailer", () => {
    expect(load("")).toBeUndefined();
    expect(load(" ")).toBeUndefined();
    expect(load(",")).toBeUndefined();
    expect(load(null)).toBeUndefined();
    expect(load("0")).toBe(0);
    expect(load(32_000)).toBe(32_000);
    expect(load("45001")).toBeUndefined();
  });
});

describe("isSameTrip", () => {
  const search = tripSearchSchema.parse({
    fromAt: "41.9,-87.6",
    toAt: "39.7,-105",
    depart: "2026-12-23T08:00",
    load: 32_000,
  });
  it("compares what would be asked of the API", () => {
    expect(isSameTrip(search, { ...search, from: "Chicago", every: 25 })).toBe(true);
    expect(isSameTrip(search, { ...search, load: 40_000 })).toBe(false);
  });
});
