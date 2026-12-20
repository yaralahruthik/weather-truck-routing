import type { Condition, RiskLevel } from "./risk";

export type Rgb = readonly [red: number, green: number, blue: number];

/** Lightness falls as danger rises from Moderate, so the order survives colour blindness. */
export const RISK_COLOURS: Record<RiskLevel, string> = {
  0: "#4fae8a",
  1: "#f3c53c",
  2: "#ee7b22",
  3: "#c9243a",
  4: "#4a1259",
};
export const UNKNOWN_COLOUR = "#7c8791";

/** One hue per condition, from barely there to strongest at the No Travel limit. */
export const CONDITION_RAMPS: Record<Condition, readonly string[]> = {
  wind: ["#cce3fd", "#6aabf1", "#257de0", "#1757ac", "#0c2f63"],
  rain: ["#c4efe4", "#5fceb4", "#00a286", "#00705d", "#003e34"],
  snow: ["#e2dbfb", "#b3a3f1", "#6a4ce2", "#4a30b0", "#291a66"],
};

export function parseHex(hex: string): Rgb {
  const value = Number.parseInt(hex.slice(1), 16);
  return [(value >> 16) & 255, (value >> 8) & 255, value & 255];
}
