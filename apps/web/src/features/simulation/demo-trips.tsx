import type { DemoTripOption } from "@/api/generated/model";
import { Button } from "@/components/ui/button";
import { DEFAULT_SPACING, tomorrowMorning, type TripSearch } from "@/features/trip-form/search";

export function DemoTrips({
  trips,
  hasFailed,
  onOpen,
}: {
  trips: readonly DemoTripOption[];
  hasFailed: boolean;
  onOpen: (search: TripSearch) => void;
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
            onClick={() => onOpen(demoSearch(trip))}
          >
            {trip.name}
          </Button>
        ))}
      </div>
    </section>
  );
}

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
