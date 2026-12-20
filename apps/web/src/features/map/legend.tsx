import type { HeatmapLayer } from "@/features/heatmap/types";
import { CONDITION_RAMPS, UNKNOWN_COLOUR } from "@/features/risk/colours";
import { CONDITION_UNITS, LEVEL_NAMES } from "@/features/risk/labels";
import { LIMITS, RISK_LEVELS } from "@/features/risk/risk";
import { RiskBadge } from "@/features/risk/risk-badge";

/** The four limits from the brief, so a colour can be read back as a Risk Level. */
export function Legend({ layer, hasUnknown }: { layer: HeatmapLayer; hasUnknown: boolean }) {
  if (layer === "risk") {
    return (
      <ul aria-label="Risk levels" className="flex flex-wrap gap-x-2 gap-y-1 sm:gap-x-3">
        {RISK_LEVELS.map((level) => (
          <li key={level} className="flex items-center gap-1 sm:gap-1.5">
            <RiskBadge level={level} /> {LEVEL_NAMES[level]}
          </li>
        ))}
        {hasUnknown && (
          <li className="flex items-center gap-1.5">
            <RiskBadge level={null} /> Unknown
          </li>
        )}
      </ul>
    );
  }
  const limits = LIMITS[layer];
  const strongest = limits[3];
  return (
    <div className="w-60">
      <div className="relative">
        <div
          className="h-2.5 rounded-full"
          style={{ background: `linear-gradient(to right, ${CONDITION_RAMPS[layer].join(", ")})` }}
        />
        {limits.slice(0, 3).map((limit) => (
          <span
            key={limit}
            className="absolute inset-y-0 w-0.5 bg-card"
            style={{ left: `${(limit / strongest) * 100}%` }}
          />
        ))}
      </div>
      <div className="relative mt-1 h-4 tabular-nums">
        <span className="absolute left-0">0</span>
        {limits.slice(0, 3).map((limit) => (
          <span
            key={limit}
            className="absolute -translate-x-1/2"
            style={{ left: `${(limit / strongest) * 100}%` }}
          >
            {limit}
          </span>
        ))}
        <span className="absolute right-0">{strongest}+</span>
      </div>
      <p className="text-muted-foreground">
        In {CONDITION_UNITS[layer]}. Marks show where each risk level starts.
      </p>
      {hasUnknown && (
        <p className="mt-1 flex items-center gap-1.5">
          <span className="size-2.5 rounded-sm" style={{ background: UNKNOWN_COLOUR }} /> No data
        </p>
      )}
    </div>
  );
}
