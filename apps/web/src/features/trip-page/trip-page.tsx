import { CatchBoundary, getRouteApi, Link } from "@tanstack/react-router";
import { cn } from "cn";
import { lazy, Suspense, useEffect, useRef, useState } from "react";

import type { MapHandle } from "@/features/map/map-panel";
import { SimulationBanner } from "@/features/simulation/simulation-banner";
import { ForecastClock } from "@/features/timeline/clock";
import { Timeline } from "@/features/timeline/timeline";
import type { TripSearch } from "@/features/trip-form/search";
import type { TripPlan } from "@/features/trip-plan/trip-plan";
import { prefersStillness } from "@/shared/motion";

import { TripPanel } from "./trip-panel";
import { useTrip } from "./use-trip";

const route = getRouteApi("/");

// The map library is most of the download, and the form does not need to wait for it.
const MapPanel = lazy(() =>
  import("@/features/map/map-panel").then((m) => ({ default: m.MapPanel })),
);

export function TripPage() {
  const search = route.useSearch();
  const navigate = route.useNavigate();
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
      <header className="flex border-b bg-card px-2">
        <Link
          to="/"
          search={{}}
          // Only the empty form is home. A trip has the same path.
          activeOptions={{ exact: true }}
          aria-label="Weather-aware truck routing, home"
          className="flex items-center gap-2.5 rounded-md px-2 py-2.5 font-semibold outline-none focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:ring-inset"
        >
          <img src="/favicon.svg" alt="" className="size-6" />
          Weather-aware truck routing
        </Link>
      </header>
      {search.simulate && (
        <SimulationBanner
          scenarioName={scenario?.name}
          hasDemoRoutes={search.demoTrip !== undefined}
        />
      )}
      <div className="flex flex-1 flex-col lg:min-h-0 lg:flex-row">
        <main
          className={cn(
            "lg:w-105 lg:shrink-0 lg:overflow-y-auto lg:border-r",
            plan && "order-2 lg:order-none",
          )}
        >
          <TripPanel
            // Other inputs start a new form, with none of the old values.
            key={JSON.stringify(search)}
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
          {/* MapLibre throws without WebGL. That must not take the form and the routes with it. */}
          <CatchBoundary getResetKey={() => "map"} errorComponent={MapUnavailable}>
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
          </CatchBoundary>
          {plan && <Timeline clock={clock} plan={plan} />}
        </div>
      </div>
    </div>
  );
}

function MapUnavailable() {
  return (
    <p className="grid flex-1 place-items-center bg-muted p-6 text-center text-sm text-muted-foreground">
      The map cannot run in this browser. You can still plan a trip and compare the routes.
    </p>
  );
}
