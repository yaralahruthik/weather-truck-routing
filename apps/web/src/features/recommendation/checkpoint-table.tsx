import { LEVEL_NAMES, routeLetter } from "@/features/risk/labels";
import { formatRate, formatWind } from "@/features/risk/readings";
import { RiskBadge } from "@/features/risk/risk-badge";
import type { Checkpoint, TripPlan } from "@/features/trip-plan/trip-plan";
import { formatLocalTime, formatMiles } from "@/shared/format";

interface CheckpointTableProps {
  plan: TripPlan;
  routeIndex: number;
  onOpen: (index: number) => void;
}

/** Everything the map shows about Checkpoints, for anyone who can't use the map. */
export function CheckpointTable({ plan, routeIndex, onOpen }: CheckpointTableProps) {
  const { checkpoints } = plan.routes[routeIndex]!;
  return (
    <section aria-labelledby="checkpoints">
      <h2 id="checkpoints" className="font-semibold">
        Checkpoints on Route {routeLetter(routeIndex)}
      </h2>
      <p className="text-sm text-muted-foreground">
        Weather when the truck gets there. Choose one to see it on the map.
      </p>
      <table className="mt-2 w-full text-[0.8125rem] tabular-nums">
        <thead className="text-left text-muted-foreground">
          <tr className="border-b">
            <th className="py-1.5 pr-2 font-medium">Mile</th>
            <th className="py-1.5 pr-2 font-medium">ETA</th>
            <th className="py-1.5 pr-2 font-medium">Weather</th>
            <th className="py-1.5 font-medium">Risk</th>
          </tr>
        </thead>
        <tbody>
          {checkpoints.map((checkpoint, index) => (
            <tr key={checkpoint.milesFromStart} className="relative border-b hover:bg-muted">
              <td className="py-1.5 pr-2 align-top">
                <button
                  type="button"
                  className="rounded-sm font-medium outline-none after:absolute after:inset-0 focus-visible:after:ring-2 focus-visible:after:ring-ring"
                  aria-label={`Show the checkpoint at ${formatMiles(checkpoint.milesFromStart)} on the map`}
                  onClick={() => onOpen(index)}
                >
                  {Math.round(checkpoint.milesFromStart)}
                </button>
              </td>
              <td className="py-1.5 pr-2 align-top">
                {formatLocalTime(checkpoint.eta, checkpoint.timeZone)}
              </td>
              <td className="py-1.5 pr-2 align-top text-muted-foreground">
                {describeWeather(checkpoint)}
              </td>
              <td className="py-1.5 align-top whitespace-nowrap">
                <span className="flex items-center gap-1.5">
                  <RiskBadge level={checkpoint.level} />
                  {checkpoint.level === null ? "Unknown" : LEVEL_NAMES[checkpoint.level]}
                </span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

function describeWeather({ weather }: Checkpoint): string {
  if (!weather) return "Not available";
  const parts = [`Wind ${formatWind(weather.windMph)}`];
  if (weather.rainInPerHr >= 0.005) parts.push(`rain ${formatRate("rain", weather.rainInPerHr)}`);
  if (weather.snowInPerHr >= 0.005) parts.push(`snow ${formatRate("snow", weather.snowInPerHr)}`);
  return parts.join(", ");
}
