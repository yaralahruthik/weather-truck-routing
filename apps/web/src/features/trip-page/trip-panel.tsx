import { Pencil } from "lucide-react";
import { useState } from "react";

import type { DemoTripOption } from "@/api/generated/model";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { CheckpointTable } from "@/features/recommendation/checkpoint-table";
import { Recommendation } from "@/features/recommendation/recommendation";
import { RouteCard } from "@/features/recommendation/route-card";
import {
  DEFAULT_SPACING,
  isSameTrip,
  tomorrowMorning,
  type TripSearch,
} from "@/features/trip-form/search";
import { TripForm } from "@/features/trip-form/trip-form";
import type { TripPlan } from "@/features/trip-plan/trip-plan";
import { formatPounds } from "@/shared/format";

import type { useTrip } from "./use-trip";

interface TripPanelProps {
  search: TripSearch;
  trip: ReturnType<typeof useTrip>;
  selected: number;
  onSelectRoute: (index: number) => void;
  onSearch: (search: TripSearch) => void;
  onOpenCheckpoint: (index: number) => void;
}

export function TripPanel(props: TripPanelProps) {
  const { search, trip, selected, onSelectRoute, onSearch, onOpenCheckpoint } = props;
  const { plan, planQuery, options, isComplete } = trip;
  const [isEditing, setIsEditing] = useState(false);
  const isPlanning = planQuery.isFetching;
  const error = isPlanning ? null : planQuery.error;
  const departureError = error?.details?.fields.find(({ field }) => field === "departure")?.message;

  const submit = (next: TripSearch) => {
    setIsEditing(false);
    // New inputs change the URL, which plans the new Trip. The same inputs change nothing, so
    // ask again if the last try failed.
    if (error && isSameTrip(next, search)) void planQuery.refetch();
    onSearch(next);
  };

  return (
    <div className="grid gap-5 p-4">
      {plan && !isEditing ? (
        <TripSummary plan={plan} search={search} onEdit={() => setIsEditing(true)} />
      ) : (
        <>
          <TripForm
            key={JSON.stringify(search)}
            search={search}
            options={options}
            isPlanning={isPlanning}
            departureError={departureError}
            onSubmit={submit}
          />
          {plan && (
            <Button variant="ghost" onClick={() => setIsEditing(false)}>
              Cancel
            </Button>
          )}
        </>
      )}

      {error && !departureError && (
        <Alert variant="destructive">
          <AlertTitle>The trip could not be planned</AlertTitle>
          <AlertDescription className="text-foreground">
            <p>{error.message}</p>
            <Button
              size="sm"
              variant="outline"
              className="mt-2"
              onClick={() => void planQuery.refetch()}
            >
              Try again
            </Button>
          </AlertDescription>
        </Alert>
      )}

      {isPlanning && <PlanningSkeleton />}
      {plan && !isPlanning && (
        <>
          <Recommendation plan={plan} />
          {plan.recommendation.outcome === "withheld" && (
            <Button variant="outline" onClick={() => void trip.checkWeatherAgain()}>
              Check the weather again
            </Button>
          )}
          <section aria-label="Routes" className="grid gap-2.5">
            {displayOrder(plan).map((index) => (
              <RouteCard
                key={index}
                plan={plan}
                index={index}
                isSelected={index === selected}
                onSelect={() => onSelectRoute(index)}
              />
            ))}
            {plan.routes.length < 3 && (
              <p className="text-sm text-muted-foreground">
                {plan.routes.length === 1 ? "Only one route" : "Only two clearly different routes"}{" "}
                could be found for this trip.
              </p>
            )}
          </section>
          <Assumptions plan={plan} />
          <CheckpointTable plan={plan} routeIndex={selected} onOpen={onOpenCheckpoint} />
        </>
      )}

      {(!isComplete || error) && options && (
        <DemoTrips
          trips={options.demoTrips}
          hasFailed={error !== null}
          onOpen={(demo) => submit(demoSearch(demo))}
        />
      )}
    </div>
  );
}

function TripSummary({
  plan,
  search,
  onEdit,
}: {
  plan: TripPlan;
  search: TripSearch;
  onEdit: () => void;
}) {
  return (
    <section aria-label="Trip" className="flex items-start gap-3">
      <div className="min-w-0 flex-1">
        <h1 className="text-lg leading-snug font-semibold text-balance">
          {plan.origin.name} to {plan.destination.name}
        </h1>
        <p className="text-sm text-muted-foreground tabular-nums">
          {formatPounds(plan.loadWeight)} load · checkpoint every {search.every ?? DEFAULT_SPACING}{" "}
          mi
        </p>
      </div>
      <Button variant="outline" className="pressable" onClick={onEdit}>
        <Pencil aria-hidden="true" /> Edit
      </Button>
    </section>
  );
}

function Assumptions({ plan: { assumptions, routeSource } }: { plan: TripPlan }) {
  const speed =
    routeSource === "demo"
      ? `a constant ${assumptions.speedMph} mph`
      : `a top speed of ${Math.round(assumptions.speedMph)} mph`;
  return (
    <p className="text-sm text-pretty text-muted-foreground">
      Times assume {speed} with no rest breaks. Required rest would make you arrive later, in
      different weather. The truck is taken to weigh {formatPounds(assumptions.emptyTruckWeightLb)}{" "}
      empty, so {formatPounds(assumptions.grossWeightLb)} with this load.
    </p>
  );
}

function DemoTrips({
  trips,
  hasFailed,
  onOpen,
}: {
  trips: readonly DemoTripOption[];
  hasFailed: boolean;
  onOpen: (trip: DemoTripOption) => void;
}) {
  return (
    <section aria-labelledby="demos" className="rounded-xl border border-dashed border-input p-3.5">
      <h2 id="demos" className="text-sm font-semibold">
        {hasFailed ? "Open a simulated demo instead" : "Or try a simulated demo"}
      </h2>
      <p className="mt-0.5 text-sm text-muted-foreground">
        Illustrative routes with made-up weather, so you can see every risk level.
      </p>
      <div className="mt-2.5 flex flex-wrap gap-2">
        {trips.map((trip) => (
          <Button
            key={trip.id}
            variant="outline"
            className="pressable h-9 bg-card"
            onClick={() => onOpen(trip)}
          >
            {trip.name}
          </Button>
        ))}
      </div>
    </section>
  );
}

function PlanningSkeleton() {
  return (
    <div role="status" className="grid gap-2.5">
      <p className="text-sm text-muted-foreground">
        Finding routes and checking the weather along them. A long trip can take 10 seconds.
      </p>
      {[0, 1, 2].map((card) => (
        <Skeleton key={card} className="h-32 rounded-xl" />
      ))}
    </div>
  );
}

/** Best first, or fastest first while there is no ranking. */
const displayOrder = ({ recommendation, routes }: TripPlan): readonly number[] =>
  recommendation.ranking.length > 0 ? recommendation.ranking : routes.map((_, index) => index);

/** A load between the two limits, so that the crosswind shows a load rule at work. */
const demoSearch = ({ id, origin, destination }: DemoTripOption): TripSearch => ({
  from: origin.label,
  fromAt: `${origin.lat},${origin.lon}`,
  to: destination.label,
  toAt: `${destination.lat},${destination.lon}`,
  depart: tomorrowMorning(),
  load: 32_000,
  every: DEFAULT_SPACING,
  simulate: "crosswind",
  demoTrip: id,
});
