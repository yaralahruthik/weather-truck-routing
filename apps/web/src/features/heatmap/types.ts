import type { Condition } from "@/features/risk/risk";

export type LonLat = readonly [lon: number, lat: number];

/** Hourly weather at scattered sample points. */
export interface WeatherField {
  samples: readonly LonLat[];
  /** The number of hourly frames. The first is at the Departure Time. */
  hours: number;
  /**
   * One value per sample per hour, with each hour's samples together:
   * `values[hour * samples.length + sample]`. NaN means the reading is missing.
   */
  values: Record<Condition, Float32Array>;
}

export type HeatmapLayer = "risk" | Condition;

export interface GridInput {
  samples: readonly LonLat[];
  routes: readonly (readonly LonLat[])[];
}

/**
 * Everything about the picture that does not change with time: which pixels lie in the
 * Corridor, and how much each nearby sample counts towards each of them.
 */
export interface Grid {
  width: number;
  height: number;
  /** Corners clockwise from the top left, as MapLibre expects. */
  corners: [LonLat, LonLat, LonLat, LonLat];
  /** Offsets of the pixels inside the Corridor. The arrays below are parallel to this one. */
  pixels: Uint32Array;
  /** From 1 at the edge of the Corridor to 255 well inside it. */
  opacity: Uint8Array;
  /** Samples used per pixel. */
  neighbours: number;
  sampleIndex: Uint16Array;
  /** Each pixel's weights sum to 1. */
  weight: Float32Array;
}

/** Whether the layer lacks any reading that it draws. */
export function isIncomplete({ values }: WeatherField, layer: HeatmapLayer): boolean {
  const drawn = layer === "risk" ? Object.values(values) : [values[layer]];
  return drawn.some((readings) => readings.some(Number.isNaN));
}
