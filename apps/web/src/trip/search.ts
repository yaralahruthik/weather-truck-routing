import { z } from "zod";

import { DemoTripId, type GetTripPlanParams, Scenario } from "@/api/generated/model";

export const SPACINGS = [10, 25, 50] as const;
export type Spacing = (typeof SPACINGS)[number];
export const DEFAULT_SPACING: Spacing = 25;

export const MAX_LOAD = 45_000;

const placeName = z.string().trim().min(1).max(120).optional().catch(undefined);
/** Latitude, then longitude. */
const coordinates = z
  .string()
  .regex(/^-?\d{1,2}(\.\d+)?,-?\d{1,3}(\.\d+)?$/)
  .optional()
  .catch(undefined);

/** An empty value is missing, not 0 lb: too light a load would understate the risk. */
const pounds = z
  .preprocess(
    (value) => (typeof value === "string" ? Number(value.trim() || Number.NaN) : value),
    z.number().int().min(0).max(MAX_LOAD),
  )
  .optional()
  .catch(undefined);

/**
 * Trip inputs as they appear in the URL, so a link reopens the same Trip. A value that is
 * missing or makes no sense is dropped, and the form asks for it again.
 */
export const tripSearchSchema = z
  .object({
    /** Names are only for show. The coordinates decide the Trip. */
    from: placeName,
    fromAt: coordinates,
    to: placeName,
    toAt: coordinates,
    /** The origin's local time. */
    depart: z.string().refine(isLocalTime).optional().catch(undefined),
    load: pounds,
    every: z.coerce.number().pipe(z.literal(SPACINGS)).optional().catch(undefined),
    /** Simulated Weather. Absent means the live forecast. */
    simulate: z.enum(Scenario).optional().catch(undefined),
    demoTrip: z.enum(DemoTripId).optional().catch(undefined),
  })
  // Demo Routes are only ever shown with Simulated Weather.
  .transform((search) =>
    search.demoTrip && !search.simulate ? { ...search, demoTrip: undefined } : search,
  );

export type TripSearch = z.infer<typeof tripSearchSchema>;

function isLocalTime(value: string): boolean {
  return /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(value) && !Number.isNaN(Date.parse(value));
}

/** The API request for these inputs, or null while any of them is missing. */
export function toPlanParams(search: TripSearch): GetTripPlanParams | null {
  const { fromAt, toAt, depart, load, every, simulate, demoTrip } = search;
  if (!depart || load === undefined) return null;
  const shared = {
    departure: depart,
    loadWeightLb: load,
    spacingMiles: every ?? DEFAULT_SPACING,
    ...(simulate && { scenario: simulate }),
  };
  if (demoTrip) return { ...shared, demoTrip };
  if (!fromAt || !toAt) return null;
  const [originLat, originLon] = parseCoordinates(fromAt);
  const [destinationLat, destinationLon] = parseCoordinates(toAt);
  return { ...shared, originLat, originLon, destinationLat, destinationLon };
}

export function parseCoordinates(value: string): [lat: number, lon: number] {
  const [lat, lon] = value.split(",").map(Number);
  return [lat!, lon!];
}

/** Whether both ask the API for the same plan. */
export const isSameTrip = (a: TripSearch, b: TripSearch): boolean =>
  JSON.stringify(toPlanParams(a)) === JSON.stringify(toPlanParams(b));

/** Eight o'clock tomorrow morning, as the `depart` value. */
export function tomorrowMorning(now = new Date()): string {
  const day = new Date(now.getFullYear(), now.getMonth(), now.getDate() + 1);
  const pad = (part: number) => String(part).padStart(2, "0");
  return `${day.getFullYear()}-${pad(day.getMonth() + 1)}-${pad(day.getDate())}T08:00`;
}
