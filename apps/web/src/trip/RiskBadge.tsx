import { RISK_COLOURS, UNKNOWN_COLOUR } from "@/domain/colours";
import { LEVEL_SYMBOLS, UNKNOWN_SYMBOL } from "@/domain/labels";
import type { RiskLevel } from "@/domain/risk";

/** The same lettered disc that marks Checkpoints on the map. Always sits beside its name. */
export function RiskBadge({ level }: { level: RiskLevel | null }) {
  const isDark = level === null || level >= 3;
  return (
    <span
      aria-hidden="true"
      className="inline-grid size-4.5 shrink-0 place-items-center rounded-full text-[0.625rem] leading-none font-bold"
      style={{
        background: level === null ? UNKNOWN_COLOUR : RISK_COLOURS[level],
        color: isDark ? "#ffffff" : "#14212b",
      }}
    >
      {level === null ? UNKNOWN_SYMBOL : LEVEL_SYMBOLS[level]}
    </span>
  );
}
