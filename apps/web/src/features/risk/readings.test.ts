import { describe, expect, it } from "vitest";

import { formatRate, formatWind } from "./readings";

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
