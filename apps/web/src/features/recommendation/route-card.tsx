import { cn } from "cn";

import { RISK_COLOURS, UNKNOWN_COLOUR } from "@/features/risk/colours";
import { LEVEL_NAMES, routeLetter } from "@/features/risk/labels";
import { RISK_LEVELS, type RiskLevel } from "@/features/risk/risk";
import { RiskBadge } from "@/features/risk/risk-badge";
import type { PlannedRoute, TripPlan } from "@/features/trip-plan/trip-plan";
import { formatDuration, formatLocalTime, formatMiles } from "@/shared/format";

import { formatRisk } from "./explain";

interface RouteCardProps {
  plan: TripPlan;
  index: number;
  isSelected: boolean;
  onSelect: () => void;
}

export function RouteCard({ plan, index, isSelected, onSelect }: RouteCardProps) {
  const route = plan.routes[index]!;
  const extra = route.seconds - Math.min(...plan.routes.map(({ seconds }) => seconds));
  const { outcome, ranking } = plan.recommendation;
  const isBest = ranking[0] === index;
  const shares = sharesOf(route);

  return (
    <button
      type="button"
      aria-pressed={isSelected}
      onClick={onSelect}
      className={cn(
        "pressable w-full rounded-xl border bg-card p-3.5 text-left outline-none focus-visible:ring-3 focus-visible:ring-ring/50",
        isSelected ? "border-foreground ring-1 ring-foreground" : "hover:border-input",
      )}
    >
      <span className="flex items-center gap-2.5">
        <span
          className={cn(
            "grid size-7 shrink-0 place-items-center rounded-md text-sm font-bold text-white",
            isSelected ? "bg-foreground" : "bg-[#6b7a84]",
          )}
        >
          <span className="sr-only">Route </span>
          {routeLetter(index)}
        </span>
        <span className="text-lg font-semibold tabular-nums">{formatDuration(route.seconds)}</span>
        <span className="text-sm text-muted-foreground tabular-nums">
          {formatMiles(route.miles)}
        </span>
        {isBest && (
          <span
            className={cn(
              "ml-auto rounded-full px-2 py-0.5 text-xs font-semibold",
              outcome === "recommended"
                ? "bg-[#1f6b50] text-white"
                : "bg-[#fbecee] text-destructive ring-1 ring-destructive/40",
            )}
          >
            {outcome === "recommended" ? "Recommended" : "Least bad"}
          </span>
        )}
      </span>

      <span className="mt-1 block text-sm text-muted-foreground tabular-nums">
        Arrives {formatLocalTime(route.arrival, plan.destination.timeZone)} ·{" "}
        {extra > 0 ? `${formatDuration(extra)} slower` : "fastest"}
      </span>

      <span aria-hidden="true" className="mt-3 flex h-2.5 gap-0.5 overflow-hidden rounded-full">
        {shares.map(({ level, miles }) => (
          <span
            key={level ?? "unknown"}
            className="min-w-1"
            style={{
              flexGrow: miles,
              background: level === null ? UNKNOWN_COLOUR : RISK_COLOURS[level],
            }}
          />
        ))}
      </span>
      <span className="mt-2 flex flex-wrap gap-x-3 gap-y-1 text-[0.8125rem] tabular-nums">
        {shares.map(({ level, miles }) => (
          <span key={level ?? "unknown"} className="flex items-center gap-1.5">
            <RiskBadge level={level} />
            {level === null ? "Unknown" : LEVEL_NAMES[level]} {formatMiles(miles)}
          </span>
        ))}
      </span>
      <span className="mt-2 block text-[0.8125rem] text-muted-foreground tabular-nums">
        {route.averageRisk === null
          ? "Average risk unknown"
          : `Average risk ${formatRisk(route.averageRisk)} out of 4`}
      </span>
    </button>
  );
}

/** Worst first, because that is what decides the ranking. */
function sharesOf(route: PlannedRoute): { level: RiskLevel | null; miles: number }[] {
  const levels = [null, ...RISK_LEVELS.toReversed()];
  return levels
    .map((level) => ({
      level,
      miles: level === null ? route.unknownMiles : route.milesByLevel[level],
    }))
    .filter(({ miles }) => miles > 0);
}
