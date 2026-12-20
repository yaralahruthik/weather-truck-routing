import {
  CONDITION_RAMPS,
  parseHex,
  RISK_COLOURS,
  type Rgb,
  UNKNOWN_COLOUR,
} from "@/domain/colours";
import { type Condition, LIMITS, RISK_LEVELS, riskLevel } from "@/domain/risk";

import type { Grid, HeatmapLayer, WeatherField } from "./types";

const CONDITIONS = ["wind", "rain", "snow"] as const;

/** Low covers most of most trips, so it stays faint and lets the map show through. */
const RISK_OPACITY = [0.3, 0.62, 0.68, 0.72, 0.8] as const;
const UNKNOWN_OPACITY = 0.6;
/**
 * Neighbouring risk colours mix this close to a limit, so the edges look smooth. The mix is
 * even at the limit itself, and everywhere else the colour is exactly the level's own.
 */
const EDGE: Record<Condition, number> = { wind: 0.8, rain: 0.01, snow: 0.05 };
const EDGE_STEPS = 8;
const RAMP_STEPS = 256;
const RAMP_OPACITY = [0.25, 0.8] as const;

export interface View {
  layer: HeatmapLayer;
  /** Hours after the Departure Time. Fractions blend the hours on either side. */
  hour: number;
  loadWeight: number;
}

/** Draws one moment of the forecast into an image buffer that it reuses for every frame. */
export class HeatmapPainter {
  /** RGBA pixels, ready for an ImageData of the grid's size. */
  readonly image: Uint8ClampedArray<ArrayBuffer>;

  readonly #grid: Grid;
  readonly #field: WeatherField;
  readonly #blended: Record<Condition, Float32Array>;

  constructor(grid: Grid, field: WeatherField) {
    this.#grid = grid;
    this.#field = field;
    this.image = new Uint8ClampedArray(grid.width * grid.height * 4);
    const perSample = () => new Float32Array(field.samples.length);
    this.#blended = { wind: perSample(), rain: perSample(), snow: perSample() };
  }

  paint({ layer, hour, loadWeight }: View): void {
    // Interpolation is linear, so blending the few samples in time first gives the same
    // weather as blending every pixel, for a fraction of the work.
    const needed = layer === "risk" ? CONDITIONS : ([layer] as const);
    let complete = true;
    for (const condition of needed) {
      complete = this.#blendHours(condition, hour) && complete;
    }

    const { pixels, opacity, weight, sampleIndex, neighbours, width } = this.#grid;
    const { wind, rain, snow } = this.#blended;
    const image = this.image;
    const single = layer === "risk" ? null : this.#blended[layer];
    const steps = layer === "risk" ? 0 : (RAMP_STEPS - 1) / LIMITS[layer][3];
    const colours = layer === "risk" ? RISK_TABLE : RAMP_TABLES[layer];

    for (let p = 0, i = 0; p < pixels.length; p++, i += neighbours) {
      let entry: number;
      if (!complete && this.#mostlyMissing(i, needed)) {
        entry = -1;
      } else if (single) {
        entry = Math.min(RAMP_STEPS - 1, Math.round(this.#at(single, i, complete) * steps));
      } else if (complete) {
        let w = 0;
        let r = 0;
        let s = 0;
        for (let n = i; n < i + neighbours; n++) {
          const share = weight[n]!;
          const sample = sampleIndex[n]!;
          w += share * wind[sample]!;
          r += share * rain[sample]!;
          s += share * snow[sample]!;
        }
        entry = this.#riskEntry(w, r, s, loadWeight);
      } else {
        entry = this.#riskEntry(
          this.#at(wind, i, false),
          this.#at(rain, i, false),
          this.#at(snow, i, false),
          loadWeight,
        );
      }

      const pixel = pixels[p]!;
      const out = pixel * 4;
      let palette = colours;
      if (entry < 0) {
        // Stripes keep "no data" from reading as a colour on the scale.
        const striped = ((pixel % width) + Math.floor(pixel / width)) % 8 < 4;
        palette = UNKNOWN_TABLE;
        entry = striped ? 0 : 1;
      }
      const from = entry * 4;
      image[out] = palette[from]!;
      image[out + 1] = palette[from + 1]!;
      image[out + 2] = palette[from + 2]!;
      image[out + 3] = (palette[from + 3]! * opacity[p]!) / 255;
    }
  }

  /** The level's colour, or a mix of two that this writes to the end of the table. */
  #riskEntry(wind: number, rain: number, snow: number, loadWeight: number): number {
    const calmer = levelNear(wind, rain, snow, loadWeight, -1);
    if (calmer === levelNear(wind, rain, snow, loadWeight, 1)) return calmer;
    const mix = MIXED_ENTRY * 4;
    for (let channel = 0; channel < 4; channel++) {
      let sum = 0;
      for (let step = 0; step < EDGE_STEPS; step++) {
        const offset = (2 * step + 1) / EDGE_STEPS - 1;
        sum += RISK_TABLE[levelNear(wind, rain, snow, loadWeight, offset) * 4 + channel]!;
      }
      RISK_TABLE[mix + channel] = Math.round(sum / EDGE_STEPS);
    }
    return MIXED_ENTRY;
  }

  /** Returns false if any sample lacks a reading at this time. */
  #blendHours(condition: Condition, hour: number): boolean {
    const { hours, values } = this.#field;
    const source = values[condition];
    const target = this.#blended[condition];
    const clamped = Math.min(Math.max(hour, 0), hours - 1);
    const before = Math.floor(clamped);
    const after = Math.min(before + 1, hours - 1);
    const share = clamped - before;
    const from = before * target.length;
    const to = after * target.length;
    let complete = true;
    for (let s = 0; s < target.length; s++) {
      const a = source[from + s]!;
      // At a whole hour the next one does not matter, even if it is missing.
      const value = share === 0 ? a : a + (source[to + s]! - a) * share;
      target[s] = value;
      if (Number.isNaN(value)) complete = false;
    }
    return complete;
  }

  #mostlyMissing(start: number, conditions: readonly Condition[]): boolean {
    const { weight, sampleIndex, neighbours } = this.#grid;
    let missing = 0;
    for (let n = start; n < start + neighbours; n++) {
      const sample = sampleIndex[n]!;
      if (conditions.some((c) => Number.isNaN(this.#blended[c][sample]!))) missing += weight[n]!;
    }
    return missing >= 0.5;
  }

  #at(values: Float32Array, start: number, complete: boolean): number {
    const { weight, sampleIndex, neighbours } = this.#grid;
    let sum = 0;
    let present = 0;
    for (let n = start; n < start + neighbours; n++) {
      const value = values[sampleIndex[n]!]!;
      if (!complete && Number.isNaN(value)) continue;
      sum += weight[n]! * value;
      present += weight[n]!;
    }
    return complete ? sum : sum / present;
  }
}

/** The level if every reading were a little lower (-1) or higher (1). */
function levelNear(wind: number, rain: number, snow: number, loadWeight: number, offset: number) {
  return riskLevel(
    wind + EDGE.wind * offset,
    rain + EDGE.rain * offset,
    snow + EDGE.snow * offset,
    loadWeight,
  );
}

/** One more entry than there are levels: the last is for the mix at an edge. */
const MIXED_ENTRY = RISK_LEVELS.length;
const RISK_TABLE = table([
  ...RISK_LEVELS.map((level) => [parseHex(RISK_COLOURS[level]), RISK_OPACITY[level]] as const),
  [[0, 0, 0], 0],
]);
const UNKNOWN_TABLE = table([
  [parseHex(UNKNOWN_COLOUR), UNKNOWN_OPACITY],
  [parseHex(UNKNOWN_COLOUR), UNKNOWN_OPACITY / 4],
]);
const RAMP_TABLES: Record<Condition, Uint8Array> = {
  wind: rampTable(CONDITION_RAMPS.wind),
  rain: rampTable(CONDITION_RAMPS.rain),
  snow: rampTable(CONDITION_RAMPS.snow),
};

function table(entries: readonly (readonly [Rgb, number])[]): Uint8Array {
  return Uint8Array.from(entries.flatMap(([rgb, opacity]) => [...rgb, Math.round(opacity * 255)]));
}

function rampTable(stops: readonly string[]): Uint8Array {
  const colours = stops.map(parseHex);
  return table(
    Array.from({ length: RAMP_STEPS }, (_, step) => {
      const t = step / (RAMP_STEPS - 1);
      const position = t * (colours.length - 1);
      const index = Math.min(Math.floor(position), colours.length - 2);
      const share = position - index;
      const channel = (c: 0 | 1 | 2) =>
        Math.round(colours[index]![c] + (colours[index + 1]![c] - colours[index]![c]) * share);
      const [clear, solid] = RAMP_OPACITY;
      return [
        [channel(0), channel(1), channel(2)],
        clear + (solid - clear) * Math.sqrt(t),
      ] as const;
    }),
  );
}
