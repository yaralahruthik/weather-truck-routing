import { describe, expect, it } from "vitest";

import { isSameTrip, toPlanParams, tripSearchSchema } from "./search";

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
