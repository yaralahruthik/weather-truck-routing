/**
 * The risk rules, mirroring `apps/api/src/truck_routing/risk.py`.
 *
 * The API classifies Checkpoints. This copy colours the heatmap, where values change every
 * animation frame. `fixtures/risk-cases.json` tests both copies against the same cases.
 */

/** Ordered by danger. The value is the level's worth in the Average Risk. */
export const RiskLevel = { Low: 0, Moderate: 1, High: 2, Severe: 3, NoTravel: 4 } as const;
export type RiskLevel = (typeof RiskLevel)[keyof typeof RiskLevel];

export const RISK_LEVELS = [0, 1, 2, 3, 4] as const satisfies readonly RiskLevel[];

export type Condition = "wind" | "rain" | "snow";

type Limits = readonly [moderate: number, high: number, severe: number, noTravel: number];

export const LIMITS: Record<Condition, Limits> = {
  wind: [25, 35, 45, 55],
  rain: [0.1, 0.25, 0.5, 1],
  snow: [0.5, 1, 2, 3],
};

/** Above these Load Weights, in pounds, strong wind counts as one level worse. */
const SEVERE_WIND_LOAD = 30_000;
const HIGH_WIND_LOAD = 40_000;

function baseWindLevel(mph: number): RiskLevel {
  const [moderate, high, severe, noTravel] = LIMITS.wind;
  if (mph < moderate) return RiskLevel.Low;
  if (mph < high) return RiskLevel.Moderate;
  if (mph < severe) return RiskLevel.High;
  if (mph < noTravel) return RiskLevel.Severe;
  return RiskLevel.NoTravel;
}

export function windLevel(mph: number, loadWeight: number): RiskLevel {
  const base = baseWindLevel(mph);
  if (base === RiskLevel.Severe && loadWeight > SEVERE_WIND_LOAD) return RiskLevel.NoTravel;
  if (base === RiskLevel.High && loadWeight > HIGH_WIND_LOAD) return RiskLevel.Severe;
  return base;
}

export function precipitationLevel(rate: number, limits: Limits): RiskLevel {
  if (rate < limits[0]) return RiskLevel.Low;
  if (rate < limits[1]) return RiskLevel.Moderate;
  if (rate < limits[2]) return RiskLevel.High;
  // Unlike the other limits, the brief puts this one's exact value in the lower level.
  if (rate <= limits[3]) return RiskLevel.Severe;
  return RiskLevel.NoTravel;
}

/** The worst of the three conditions. Allocates nothing, because the heatmap runs it per pixel. */
export function riskLevel(wind: number, rain: number, snow: number, loadWeight: number): RiskLevel {
  const fromWind = windLevel(wind, loadWeight);
  const fromRain = precipitationLevel(rain, LIMITS.rain);
  const fromSnow = precipitationLevel(snow, LIMITS.snow);
  const wettest = fromRain > fromSnow ? fromRain : fromSnow;
  return fromWind > wettest ? fromWind : wettest;
}
