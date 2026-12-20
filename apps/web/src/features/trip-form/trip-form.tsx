import { useForm } from "@tanstack/react-form";
import { z } from "zod";

import type { Scenario, SimulationOptions } from "@/api/generated/model";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import { formatPounds } from "@/shared/format";

import { type ChosenPlace, FieldError, PlaceField } from "./place-field";
import {
  DEFAULT_SPACING,
  MAX_LOAD,
  type Spacing,
  SPACINGS,
  tomorrowMorning,
  type TripSearch,
} from "./search";

const place = (message: string) =>
  z
    .object({ label: z.string(), at: z.string() })
    .nullable()
    .refine((value) => value !== null, message);

const formSchema = z.object({
  from: place("Choose where the trip starts."),
  to: place("Choose where the trip ends."),
  depart: z.string().min(1, "Choose a departure date and time."),
  load: z
    .string()
    .trim()
    .min(1, "Enter the weight of the cargo. Use 0 if the trailer is empty.")
    .refine((value) => /^\d[\d,]*$/.test(value), "Use a whole number of pounds.")
    .refine(
      (value) => Number(value.replaceAll(",", "")) <= MAX_LOAD,
      `The most a standard truck can carry is ${formatPounds(MAX_LOAD)}.`,
    ),
  every: z.literal(SPACINGS),
  weather: z.string(),
});

/** What the driver has entered so far, which may still be incomplete. */
type FormValues = z.input<typeof formSchema>;

interface TripFormProps {
  search: TripSearch;
  options: SimulationOptions | undefined;
  isPlanning: boolean;
  /** A problem the API found with one input. */
  departureError: string | undefined;
  onSubmit: (search: TripSearch) => void;
}

const LIVE = "live";
const FIELD_ORDER = ["from", "to", "depart", "load"] as const;

export function TripForm(props: TripFormProps) {
  const { search, options, isPlanning, departureError, onSubmit } = props;
  const demo = options?.demoTrips.find(({ id }) => id === search.demoTrip);
  const defaultValues: FormValues = {
    from: chosen(search.from, search.fromAt),
    to: chosen(search.to, search.toAt),
    depart: search.depart ?? tomorrowMorning(),
    load: search.load === undefined ? "" : search.load.toLocaleString("en-US"),
    every: search.every ?? DEFAULT_SPACING,
    weather: search.simulate ?? LIVE,
  };

  const form = useForm({
    defaultValues,
    validators: { onSubmit: formSchema },
    onSubmitInvalid: ({ formApi }) => {
      const first = FIELD_ORDER.find((name) => formApi.getFieldMeta(name)?.errors.length);
      if (first) document.getElementById(first)?.focus();
    },
    onSubmit: ({ value }) => {
      const isSameTrip =
        value.from?.at === defaultValues.from?.at && value.to?.at === defaultValues.to?.at;
      onSubmit({
        from: value.from?.label,
        fromAt: value.from?.at,
        to: value.to?.label,
        toAt: value.to?.at,
        depart: value.depart,
        load: Number(value.load.replaceAll(",", "")),
        every: value.every,
        simulate: value.weather === LIVE ? undefined : (value.weather as Scenario),
        // Other places, or live weather, need real Routes.
        demoTrip: isSameTrip && value.weather !== LIVE ? search.demoTrip : undefined,
      });
    },
  });

  return (
    <form
      noValidate
      aria-label="Trip details"
      className="grid gap-4"
      onSubmit={(event) => {
        event.preventDefault();
        void form.handleSubmit();
      }}
    >
      <form.Field name="from">
        {(field) => (
          <PlaceField
            id="from"
            label="Origin"
            value={field.state.value}
            onChange={field.handleChange}
            error={firstMessage(field.state.meta.errors)}
          />
        )}
      </form.Field>
      <form.Field name="to">
        {(field) => (
          <PlaceField
            id="to"
            label="Destination"
            value={field.state.value}
            onChange={field.handleChange}
            error={firstMessage(field.state.meta.errors)}
          />
        )}
      </form.Field>

      <div className="grid gap-4 sm:grid-cols-[1.35fr_1fr]">
        <form.Field name="depart">
          {(field) => {
            const error = firstMessage(field.state.meta.errors) ?? departureError;
            return (
              <div className="grid content-start gap-1.5">
                <Label htmlFor="depart">Departure</Label>
                <Input
                  id="depart"
                  type="datetime-local"
                  className="h-10 bg-card"
                  value={field.state.value}
                  onChange={(event) => field.handleChange(event.target.value)}
                  aria-invalid={error !== undefined}
                  aria-describedby="depart-hint depart-error"
                />
                <p id="depart-hint" className="text-xs text-muted-foreground">
                  Local time at the origin
                </p>
                <FieldError id="depart" message={error} />
              </div>
            );
          }}
        </form.Field>
        <form.Field name="load">
          {(field) => {
            const error = firstMessage(field.state.meta.errors);
            return (
              <div className="grid content-start gap-1.5">
                <Label htmlFor="load">Load weight (lb)</Label>
                <Input
                  id="load"
                  inputMode="numeric"
                  autoComplete="off"
                  placeholder="32,000"
                  className="h-10 bg-card tabular-nums"
                  value={field.state.value}
                  onChange={(event) => field.handleChange(event.target.value)}
                  aria-invalid={error !== undefined}
                  aria-describedby="load-hint load-error"
                />
                <p id="load-hint" className="text-xs text-muted-foreground">
                  Cargo only, not the truck
                </p>
                <FieldError id="load" message={error} />
              </div>
            );
          }}
        </form.Field>
      </div>

      <div className="grid gap-4 sm:grid-cols-[1.35fr_1fr]">
        <form.Field name="weather">
          {(field) => (
            <div className="grid content-start gap-1.5">
              <Label htmlFor="weather">Weather</Label>
              <NativeSelect
                id="weather"
                className="w-full [&_select]:h-10 [&_select]:bg-card"
                value={field.state.value}
                onChange={(event) => field.handleChange(event.target.value)}
              >
                <NativeSelectOption value={LIVE} disabled={demo !== undefined}>
                  Live forecast
                </NativeSelectOption>
                {options?.scenarios.map(({ id, name }) => (
                  <NativeSelectOption key={id} value={id}>
                    Simulated: {name}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
              {demo && (
                <p className="text-xs text-muted-foreground">
                  Demo routes only work with simulated weather.
                </p>
              )}
            </div>
          )}
        </form.Field>
        <form.Field name="every">
          {(field) => (
            <div className="grid content-start gap-1.5">
              <Label id="every-label">Checkpoint every</Label>
              <ToggleGroup
                aria-labelledby="every-label"
                variant="outline"
                spacing={0}
                className="w-full"
                value={[String(field.state.value)]}
                onValueChange={([next]) => next && field.handleChange(Number(next) as Spacing)}
              >
                {SPACINGS.map((miles) => (
                  <ToggleGroupItem
                    key={miles}
                    value={String(miles)}
                    aria-label={`${miles} miles`}
                    className="h-10 flex-1 bg-card px-1! tabular-nums aria-pressed:bg-primary aria-pressed:text-primary-foreground"
                  >
                    {miles} mi
                  </ToggleGroupItem>
                ))}
              </ToggleGroup>
            </div>
          )}
        </form.Field>
      </div>

      <Button type="submit" className="pressable h-11 text-base" disabled={isPlanning}>
        {isPlanning ? "Comparing routes…" : "Compare routes"}
      </Button>
    </form>
  );
}

function chosen(label: string | undefined, at: string | undefined): ChosenPlace | null {
  return at ? { label: label ?? at, at } : null;
}

function firstMessage(errors: readonly unknown[]): string | undefined {
  const [first] = errors;
  return typeof first === "object" && first !== null && "message" in first
    ? String(first.message)
    : undefined;
}
