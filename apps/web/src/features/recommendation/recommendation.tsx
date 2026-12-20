import { cn } from "cn";
import { CircleCheck, CircleHelp, OctagonX } from "lucide-react";

import type { TripPlan } from "@/features/trip-plan/trip-plan";

import { explain } from "./explain";

const STYLES = {
  recommended: {
    Icon: CircleCheck,
    box: "border-[#2b7a5e]/40 bg-[#e9f5f0]",
    icon: "text-[#1f6b50]",
  },
  least_bad: {
    Icon: OctagonX,
    box: "border-destructive/40 bg-[#fbecee]",
    icon: "text-destructive",
  },
  withheld: { Icon: CircleHelp, box: "border-input bg-muted", icon: "text-muted-foreground" },
} as const;

export function Recommendation({ plan }: { plan: TripPlan }) {
  const { title, reason } = explain(plan);
  const { Icon, box, icon } = STYLES[plan.recommendation.outcome];
  return (
    <section aria-labelledby="recommendation" className={cn("rounded-xl border p-3.5", box)}>
      <h2 id="recommendation" className="flex items-center gap-2 text-lg font-semibold">
        <Icon className={cn("size-5 shrink-0", icon)} aria-hidden="true" />
        {title}
      </h2>
      <p className="mt-1 text-sm text-pretty">{reason}</p>
      {plan.weatherSource === "simulated" && (
        <p className="mt-1.5 text-sm font-medium">Based on simulated weather, not a forecast.</p>
      )}
    </section>
  );
}
