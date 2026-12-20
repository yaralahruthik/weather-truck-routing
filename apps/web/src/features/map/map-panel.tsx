import { type RefObject, useEffect, useImperativeHandle, useMemo, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import { type HeatmapLayer, isIncomplete, type WeatherField } from "@/features/heatmap/types";
import type { ForecastClock } from "@/features/timeline/clock";
import type { TripPlan } from "@/features/trip-plan/trip-plan";

import { Legend } from "./legend";
import { TripMap } from "./trip-map";

const LAYERS: { value: HeatmapLayer; label: string }[] = [
  { value: "risk", label: "Risk" },
  { value: "wind", label: "Wind" },
  { value: "rain", label: "Rain" },
  { value: "snow", label: "Snow" },
];

export interface MapHandle {
  openCheckpoint: (index: number) => void;
}

interface MapPanelProps {
  ref: RefObject<MapHandle | null>;
  clock: ForecastClock;
  plan: TripPlan | null;
  selected: number;
  onSelectRoute: (index: number) => void;
  weather: { field: WeatherField | undefined; failed: boolean; retry: () => void };
}

export function MapPanel({ ref, clock, plan, selected, onSelectRoute, weather }: MapPanelProps) {
  const container = useRef<HTMLDivElement>(null);
  const legend = useRef<HTMLDivElement>(null);
  const tripMap = useRef<TripMap | null>(null);
  const selectRoute = useRef(onSelectRoute);
  const selectedNow = useRef(selected);
  const [layer, setLayer] = useState<HeatmapLayer>("risk");
  const [isBroken, setIsBroken] = useState(false);
  const [drawnField, setDrawnField] = useState<WeatherField>();

  useEffect(() => {
    selectRoute.current = onSelectRoute;
    selectedNow.current = selected;
  });

  useEffect(() => {
    const map = new TripMap(container.current!, clock, {
      legend: () => legend.current,
      onSelectRoute: (index) => selectRoute.current(index),
      onBroken: setIsBroken,
    });
    tripMap.current = map;
    return () => map.destroy();
  }, [clock]);

  useEffect(() => {
    void tripMap.current!.showTrip(plan, selectedNow.current);
  }, [plan, clock]);

  const { field } = weather;
  useEffect(() => {
    if (!field || !plan) return;
    let isCurrent = true;
    void tripMap.current!.showWeather(field).then(() => isCurrent && setDrawnField(field));
    return () => {
      isCurrent = false;
    };
  }, [field, plan]);

  useEffect(() => {
    void tripMap.current!.selectRoute(selected);
  }, [selected]);

  useImperativeHandle(ref, () => ({
    openCheckpoint: (index) => {
      // On a phone the list is below the map.
      container.current?.scrollIntoView({ block: "nearest" });
      void tripMap.current?.openCheckpoint(index);
    },
  }));

  const chooseLayer = (next: HeatmapLayer) => {
    setLayer(next);
    void tripMap.current!.setLayer(next);
  };
  const hasGaps = useMemo(() => field !== undefined && isIncomplete(field, layer), [field, layer]);
  // The risk legend also explains the Checkpoints.
  const hasUnknown =
    hasGaps || (layer === "risk" && plan?.routes.some((route) => route.unknownMiles > 0) === true);
  const isDrawn = field !== undefined && drawnField === field;

  // Each of these can make the legend grow over an open popup.
  useEffect(() => {
    tripMap.current!.keepPopupClear();
  }, [layer, hasUnknown, isDrawn, weather.failed]);

  return (
    <div className="relative min-h-0 flex-1 bg-[#f2f3f0]">
      <div
        ref={container}
        role="region"
        aria-label="Map of the routes and the weather along them"
        // MapLibre makes its container `position: relative`, so it needs a size of its own.
        className="size-full"
      />
      {isBroken && (
        <p className="absolute inset-0 grid place-items-center p-6 text-center text-sm text-muted-foreground">
          The map could not load. The routes and their risks are still listed beside it.
        </p>
      )}
      {plan && (
        <div
          ref={legend}
          data-testid="legend"
          className="absolute top-2 left-2 max-w-[calc(100%-1rem)] rounded-lg bg-card p-2 text-[0.6875rem] shadow-md ring-1 ring-border sm:top-3 sm:left-3 sm:text-xs"
        >
          <ToggleGroup
            aria-label="Heatmap layer"
            spacing={0}
            value={[layer]}
            onValueChange={([next]) => next && chooseLayer(next as HeatmapLayer)}
          >
            {LAYERS.map(({ value, label }) => (
              <ToggleGroupItem
                key={value}
                value={value}
                className="h-8 min-w-13 rounded-md! px-3! aria-pressed:bg-primary aria-pressed:text-primary-foreground"
              >
                {label}
              </ToggleGroupItem>
            ))}
          </ToggleGroup>
          <div className="mt-2 sm:px-1">
            <Legend layer={layer} hasUnknown={hasUnknown} />
            <p className="mt-1.5 max-w-88 text-muted-foreground">
              {plan.weatherSource === "simulated" && (
                <strong className="text-foreground">Simulated. </strong>
              )}
              <span className="hidden sm:inline">
                Shading follows the slider. Circles show the risk when the truck gets there.
              </span>
            </p>
          </div>
          <p role="status" className="px-1 empty:hidden">
            {!weather.failed && !isDrawn && (
              <span className="mt-1.5 block text-muted-foreground">Loading the heatmap…</span>
            )}
            {weather.failed && (
              <span className="mt-1.5 flex items-center gap-2">
                The heatmap could not load.
                <Button size="xs" variant="outline" onClick={weather.retry}>
                  Try again
                </Button>
              </span>
            )}
          </p>
        </div>
      )}
    </div>
  );
}
