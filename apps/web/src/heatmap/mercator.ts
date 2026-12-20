import type { LonLat } from "./types";

const EARTH_CIRCUMFERENCE_MILES = 24_901;

/** Web Mercator, with the world spanning 0 to 1 on both axes and y pointing south. */
export function project([lon, lat]: LonLat): [x: number, y: number] {
  const sin = Math.sin((lat * Math.PI) / 180);
  return [lon / 360 + 0.5, 0.5 - Math.log((1 + sin) / (1 - sin)) / (4 * Math.PI)];
}

export function unproject(x: number, y: number): LonLat {
  return [(x - 0.5) * 360, (Math.atan(Math.sinh(Math.PI * (1 - 2 * y))) * 180) / Math.PI];
}

/** Ground miles covered by one unit of the projection. It shrinks away from the equator. */
export function milesPerUnit(y: number): number {
  const lat = Math.atan(Math.sinh(Math.PI * (1 - 2 * y)));
  return EARTH_CIRCUMFERENCE_MILES * Math.cos(lat);
}
