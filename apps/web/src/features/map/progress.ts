import type { PlannedRoute } from "@/features/trip-plan/trip-plan";

/** Where the truck is, as [longitude, latitude]. It waits at the destination once there. */
export function truckPosition(route: PlannedRoute, hour: number): [lon: number, lat: number] {
  const { points } = route;
  const seconds = hour * 3600;
  let low = 0;
  let high = points.length - 1;
  while (low < high) {
    const middle = (low + high) >> 1;
    if (points[middle]!.seconds < seconds) low = middle + 1;
    else high = middle;
  }
  const after = points[low]!;
  const before = points[low - 1];
  if (!before || seconds >= after.seconds) return [after.lon, after.lat];
  const share = (seconds - before.seconds) / (after.seconds - before.seconds);
  return [
    before.lon + (after.lon - before.lon) * share,
    before.lat + (after.lat - before.lat) * share,
  ];
}
