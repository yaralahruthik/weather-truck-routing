import { Pause, Play } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Slider } from "@/components/ui/slider";
import type { TripPlan } from "@/features/trip-plan/trip-plan";
import { formatLocalTime } from "@/shared/format";

import { type ForecastClock, LAST_HOUR } from "./clock";
import { useClock } from "./use-clock";

const MARKS = [0, 12, 24, 36, 48];

export function Timeline({ clock, plan }: { clock: ForecastClock; plan: TripPlan }) {
  const { hour, playing } = useClock(clock);
  const time = formatLocalTime(Date.parse(plan.departure) + hour * 3_600_000, plan.origin.timeZone);
  const offset = hour === 0 ? "at departure" : `${hour} h after departure`;

  return (
    <section
      aria-label="Forecast time"
      className="flex items-center gap-3 border-t bg-card px-3 py-2.5 sm:px-4"
    >
      <Button
        variant="outline"
        className="pressable size-10 shrink-0 rounded-full"
        aria-label={playing ? "Pause forecast" : "Play forecast"}
        onClick={() => clock.toggle()}
      >
        {playing ? (
          <Pause className="fill-current" />
        ) : (
          <Play className="translate-x-px fill-current" />
        )}
      </Button>
      <div className="min-w-0 flex-1">
        <p className="flex flex-wrap items-baseline gap-x-2 text-sm">
          <span className="font-semibold tabular-nums">{time}</span>
          <span className="text-muted-foreground tabular-nums">{offset}</span>
        </p>
        <Slider
          className="mt-2"
          min={0}
          max={LAST_HOUR}
          step={1}
          largeStep={6}
          value={[hour]}
          onValueChange={(value) => clock.seek(typeof value === "number" ? value : value[0]!)}
          getAriaLabel={() => "Hours after departure"}
          getAriaValueText={() => `${time}, ${offset}`}
        />
        <div
          aria-hidden="true"
          className="mt-1 flex justify-between text-[0.6875rem] text-muted-foreground tabular-nums"
        >
          {MARKS.map((mark) => (
            <span key={mark}>{mark === 0 ? "0 h" : mark}</span>
          ))}
        </div>
      </div>
    </section>
  );
}
