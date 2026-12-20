import { createFileRoute } from "@tanstack/react-router";
import { cn } from "cn";
import { TriangleAlert } from "lucide-react";
import { lazy, Suspense, useEffect, useRef, useState } from "react";

import type { MapHandle } from "@/features/map/map-panel";
import { ForecastClock } from "@/features/timeline/clock";
import { Timeline } from "@/features/timeline/timeline";
import { type TripSearch, tripSearchSchema } from "@/features/trip-form/search";
import { TripPanel } from "@/features/trip-page/trip-panel";
import { useTrip } from "@/features/trip-page/use-trip";
import type { TripPlan } from "@/features/trip-plan/trip-plan";
import { prefersStillness } from "@/shared/motion";

export const Route = createFileRoute("/")({
  validateSearch: tripSearchSchema,
  component: TripPage,
});

// The map library is most of the download, and the form does not need to wait for it.
const MapPanel = lazy(() =>
  import("@/features/map/map-panel").then((m) => ({ default: m.MapPanel })),
);

function TripPage() {
  const search = Route.useSearch();
  const navigate = Route.useNavigate();
  const trip = useTrip(search);
  const { plan, weatherQuery, field } = trip;
  const [clock] = useState(() => new ForecastClock(prefersStillness));
  const map = useRef<MapHandle>(null);

  // A choice belongs to one plan. A new plan starts on its best Route again.
  const [choice, setChoice] = useState<{ plan: TripPlan; index: number } | null>(null);
  const selected =
    choice && choice.plan === plan ? choice.index : (plan?.recommendation.ranking[0] ?? 0);
  const selectRoute = (index: number) => plan && setChoice({ plan, index });

  useEffect(() => clock.reset(), [clock, plan]);

  const scenario = trip.options?.scenarios.find(({ id }) => id === search.simulate);
  const openSearch = (next: TripSearch) => void navigate({ search: next });

  return (
    <div className="flex min-h-dvh flex-col lg:h-dvh">
      <header className="flex items-center gap-2.5 border-b bg-card px-4 py-2.5">
        <img src="/favicon.svg" alt="" className="size-6" />
        <p className="font-semibold">Weather-aware truck routing</p>
      </header>
      {search.simulate && (
        <p
          role="note"
          className="flex items-start gap-2 bg-[#f3c53c] px-4 py-2 text-sm text-[#14212b] sm:items-center"
        >
          <TriangleAlert className="mt-0.5 size-4 shrink-0 sm:mt-0" aria-hidden="true" />
          <span>
            <strong>Simulated weather, not a forecast.</strong>{" "}
            {scenario && `Scenario: ${scenario.name.toLowerCase()}.`}{" "}
            {search.demoTrip && "Routes are illustrative and not for navigation."}
          </span>
        </p>
      )}
      <div className="flex flex-1 flex-col lg:min-h-0 lg:flex-row">
        <main
          className={cn(
            "lg:w-105 lg:shrink-0 lg:overflow-y-auto lg:border-r",
            plan && "order-2 lg:order-none",
          )}
        >
          <TripPanel
            search={search}
            trip={trip}
            selected={selected}
            onSelectRoute={selectRoute}
            onSearch={openSearch}
            onOpenCheckpoint={(index) => map.current?.openCheckpoint(index)}
          />
        </main>
        <div
          className={cn("flex min-w-0 flex-col lg:h-auto lg:flex-1", plan ? "h-[64svh]" : "h-80")}
        >
          <Suspense fallback={<div className="flex-1 bg-muted" />}>
            <MapPanel
              ref={map}
              clock={clock}
              plan={plan}
              selected={selected}
              onSelectRoute={selectRoute}
              weather={{
                field,
                failed: weatherQuery.isError,
                retry: () => void weatherQuery.refetch(),
              }}
            />
          </Suspense>
          {plan && <Timeline clock={clock} plan={plan} />}
        </div>
      </div>
    </div>
  );
}
