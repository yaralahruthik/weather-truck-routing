import { describe, expect, it } from "vitest";

import shared from "../../../../../fixtures/risk-cases.json";
import { riskLevel } from "./risk";

describe("riskLevel", () => {
  // Unknown has no readings to classify, so only the API's side of those cases applies here.
  const known = shared.cases.filter((c) => c.level !== null);

  it.each(known)("wind $wind, rain $rain, snow $snow, load $load is level $level", (c) => {
    expect(riskLevel(c.wind ?? 0, c.rain ?? 0, c.snow ?? 0, c.load)).toBe(c.level);
  });
});
