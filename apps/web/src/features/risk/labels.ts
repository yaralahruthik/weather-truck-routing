import type { Condition, RiskLevel } from "./risk";

export const LEVEL_NAMES: Record<RiskLevel, string> = {
  0: "Low",
  1: "Moderate",
  2: "High",
  3: "Severe",
  4: "No Travel",
};

/** Shown inside markers, so a level never depends on its colour alone. */
export const LEVEL_SYMBOLS: Record<RiskLevel, string> = { 0: "L", 1: "M", 2: "H", 3: "S", 4: "✕" };
export const UNKNOWN_SYMBOL = "?";

export const CONDITION_NAMES: Record<Condition, string> = {
  wind: "Wind",
  rain: "Rain",
  snow: "Snow",
};
export const CONDITION_UNITS: Record<Condition, string> = {
  wind: "mph",
  rain: "in/hr",
  snow: "in/hr",
};

export const routeLetter = (index: number): string => String.fromCharCode(65 + index);
