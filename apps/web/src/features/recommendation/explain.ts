import type { Criterion } from "@/api/generated/model";
import { LEVEL_NAMES, routeLetter } from "@/features/risk/labels";
import { RiskLevel } from "@/features/risk/risk";
import type { PlannedRoute, TripPlan } from "@/features/trip-plan/trip-plan";
import { formatDuration, formatMiles } from "@/shared/format";

export interface Explanation {
  title: string;
  reason: string;
}

/** Says in plain words why a Route was chosen, or why none was. */
export function explain({ routes, recommendation }: TripPlan): Explanation {
  const { outcome, ranking, decidedBy } = recommendation;
  const [bestIndex, nextIndex] = ranking;
  if (outcome === "withheld" || bestIndex === undefined) {
    return {
      title: "No recommendation yet",
      reason: "Weather is missing for part of the trip, so the routes can't be compared safely.",
    };
  }

  const best = routes[bestIndex]!;
  const next = nextIndex === undefined ? undefined : routes[nextIndex];
  const letter = routeLetter(bestIndex);
  const comparison =
    next && decidedBy === "travel_time" && outcome === "least_bad"
      ? `Its average risk is the same as on Route ${routeLetter(nextIndex!)}, and it is ${formatDuration(next.seconds - best.seconds)} faster.`
      : next && decidedBy
        ? compare(decidedBy, best, next, `Route ${routeLetter(nextIndex!)}`)
        : routes.length === 1
          ? "It is the only route we found."
          : "The routes are equal on every measure.";

  if (outcome === "least_bad") {
    return {
      title: routes.length === 1 ? "Don't travel this route" : "Don't travel any of these routes",
      reason: `Every route has No Travel weather. Route ${letter} is the least bad: ${lowerFirst(comparison)}${whyMoreNoTravel(best, routes)} Consider a different departure time.`,
    };
  }
  const faster = bestIndex > 0 && nextIndex !== 0 ? whyNotFastest(best, routes[0]!) : "";
  return { title: `Take Route ${letter}`, reason: `${comparison}${faster}` };
}

/** The fastest Route is always Route A. A driver will ask about it even if it came last. */
function whyNotFastest(best: PlannedRoute, fastest: PlannedRoute): string {
  const worse = DANGEROUS_LEVELS.find(
    (level) => fastest.milesByLevel[level] > best.milesByLevel[level],
  );
  const problem =
    worse === undefined
      ? "a higher average risk"
      : `${formatMiles(fastest.milesByLevel[worse]).replace(" mi", "")} ${LEVEL_NAMES[worse]} miles`;
  return ` Route A is ${formatDuration(best.seconds - fastest.seconds)} faster, but has ${problem}.`;
}

/** The Least-Bad Route has the lowest Average Risk, which need not mean the fewest No Travel miles. */
function whyMoreNoTravel(best: PlannedRoute, routes: readonly PlannedRoute[]): string {
  const noTravelMiles = routes.map((route) => Math.round(route.milesByLevel[RiskLevel.NoTravel]));
  const ours = Math.round(best.milesByLevel[RiskLevel.NoTravel]);
  const fewest = Math.min(...noTravelMiles);
  if (ours <= fewest) return "";
  const rival = `Route ${routeLetter(noTravelMiles.indexOf(fewest))}`;
  return ` It has ${ours} No Travel miles, against ${fewest} on ${rival}, but is less dangerous overall.`;
}

const DANGEROUS_LEVELS = [RiskLevel.NoTravel, RiskLevel.Severe, RiskLevel.High] as const;

function compare(
  criterion: Criterion,
  best: PlannedRoute,
  next: PlannedRoute,
  rival: string,
): string {
  const levelMiles = (level: RiskLevel) => {
    const [ours, theirs] = tellApart(best.milesByLevel[level], next.milesByLevel[level]);
    return `It has ${ours} ${LEVEL_NAMES[level]} miles, against ${theirs} on ${rival}.`;
  };
  switch (criterion) {
    case "no_travel_miles":
      return levelMiles(RiskLevel.NoTravel);
    case "severe_miles":
      return levelMiles(RiskLevel.Severe);
    case "high_miles":
      return levelMiles(RiskLevel.High);
    case "average_risk":
      return compareAverageRisk(best.averageRisk!, next.averageRisk!, rival);
    case "travel_time":
      return `The weather risk is the same, and it is ${formatDuration(next.seconds - best.seconds)} faster than ${rival}.`;
  }
}

/** Adds decimals until the two differ, so that a close result does not look like a tie. */
function compareAverageRisk(ours: number, theirs: number, rival: string): string {
  const digits = [2, 3, 4].find((count) => ours.toFixed(count) !== theirs.toFixed(count));
  if (digits === undefined) return `Its average risk is very slightly lower than on ${rival}.`;
  return `Its average risk is ${ours.toFixed(digits)} out of 4, against ${theirs.toFixed(digits)} on ${rival}.`;
}

/** Two distances as words, with a decimal only if they would otherwise look equal. */
function tellApart(ours: number, theirs: number): [string, string] {
  const digits = Math.round(ours) === Math.round(theirs) ? 1 : 0;
  const show = (miles: number) =>
    miles === 0 ? "no" : miles.toLocaleString("en-US", { maximumFractionDigits: digits });
  return [show(ours), show(theirs)];
}

/** The Average Risk, from 0 for all Low to 4 for all No Travel. */
export const formatRisk = (risk: number | null): string =>
  risk === null ? "unknown" : risk.toFixed(2);

const lowerFirst = (text: string): string => text.charAt(0).toLowerCase() + text.slice(1);
