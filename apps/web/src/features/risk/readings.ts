import { type Condition, LIMITS, precipitationLevel, windLevel } from "./risk";

export const formatWind = (mph: number): string => `${formatReading("wind", mph, 0)} mph`;

/** Two decimals, because the first rain limit is 0.10 in/hr. */
export const formatRate = (condition: "rain" | "snow", rate: number): string =>
  `${formatReading(condition, rate, 2)} in/hr`;

/**
 * Adds decimals when rounding would move the reading across a limit. Otherwise 24.6 mph would
 * read as 25, which is Moderate, beside a level of Low.
 */
function formatReading(condition: Condition, value: number, decimals: number): string {
  const level = (reading: number) =>
    condition === "wind" ? windLevel(reading, 0) : precipitationLevel(reading, LIMITS[condition]);
  let text = value.toFixed(decimals);
  for (let more = decimals + 1; level(Number(text)) !== level(value) && more <= 4; more++) {
    text = value.toFixed(more);
  }
  return text;
}
