import { useSyncExternalStore } from "react";

import type { ForecastClock } from "./clock";

/** Re-renders only when the whole hour or the playing state changes, never per frame. */
export function useClock(clock: ForecastClock): { hour: number; playing: boolean } {
  const hour = useSyncExternalStore(clock.subscribe, () => clock.target);
  const playing = useSyncExternalStore(clock.subscribe, () => clock.playing);
  return { hour, playing };
}
