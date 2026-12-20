import { describe, expect, it } from "vitest";

import { formatDuration, formatLocalTime, formatMiles } from "./format";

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
