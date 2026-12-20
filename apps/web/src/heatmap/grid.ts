import { distanceToMarked } from "./distance";
import { milesPerUnit, project, unproject } from "./mercator";
import type { Grid, GridInput, LonLat } from "./types";

export const CORRIDOR_MILES = 25;
/** The Corridor fades out over this distance, centred on its edge. */
const FADE_MILES = 10;

const LONGEST_SIDE = 512;
/**
 * A long trip needs more pixels to keep its thin Corridor smooth, and can afford them because
 * most of its picture is empty.
 */
const LONGEST_SIDE_FOR_LONG_TRIPS = 1024;
const MILES_PER_PIXEL_WANTED = 2;

/** Weights kept for each pixel. A pixel rarely borders more samples than this. */
const NEIGHBOURS = 8;
/** Samples checked for a border, closest first. */
const CANDIDATES = 24;

export function buildGrid({ samples, routes }: GridInput): Grid {
  if (samples.length === 0) throw new Error("the heatmap needs at least one sample");
  const lines = routes.map((route) => route.map(project));
  const frame = frameAround(lines.flat());
  const { pixels, opacity } = corridor(lines, frame);
  return {
    width: frame.width,
    height: frame.height,
    corners: cornersOf(frame),
    pixels,
    opacity,
    ...weigh(samples.map(project), pixels, frame),
  };
}

type Point = [x: number, y: number];

interface Frame {
  left: number;
  top: number;
  /** The projection's units per pixel. */
  scale: number;
  width: number;
  height: number;
}

function frameAround(points: readonly Point[]): Frame {
  let [left, top, right, bottom] = [Infinity, Infinity, -Infinity, -Infinity];
  for (const [x, y] of points) {
    left = Math.min(left, x);
    right = Math.max(right, x);
    top = Math.min(top, y);
    bottom = Math.max(bottom, y);
  }
  // The northern edge has the fewest miles per unit, so it needs the widest margin.
  const margin = (CORRIDOR_MILES + FADE_MILES) / milesPerUnit(top);
  left -= margin;
  right += margin;
  top -= margin;
  bottom += margin;

  const longest = Math.max(right - left, bottom - top);
  const miles = longest * milesPerUnit((top + bottom) / 2);
  const side = Math.min(
    LONGEST_SIDE_FOR_LONG_TRIPS,
    Math.max(LONGEST_SIDE, Math.round(miles / MILES_PER_PIXEL_WANTED)),
  );
  const scale = longest / side;
  return {
    left,
    top,
    scale,
    width: Math.ceil((right - left) / scale),
    height: Math.ceil((bottom - top) / scale),
  };
}

function cornersOf({ left, top, scale, width, height }: Frame): [LonLat, LonLat, LonLat, LonLat] {
  const right = left + width * scale;
  const bottom = top + height * scale;
  return [
    unproject(left, top),
    unproject(right, top),
    unproject(right, bottom),
    unproject(left, bottom),
  ];
}

function corridor(lines: readonly (readonly Point[])[], frame: Frame) {
  const { left, top, scale, width, height } = frame;
  const onRoute = new Uint8Array(width * height);
  const mark = (x: number, y: number) => {
    const column = Math.floor((x - left) / scale);
    const row = Math.floor((y - top) / scale);
    onRoute[row * width + column] = 1;
  };
  for (const line of lines) {
    for (let i = 1; i < line.length; i++) {
      const [ax, ay] = line[i - 1]!;
      const [bx, by] = line[i]!;
      const steps = Math.ceil(Math.max(Math.abs(bx - ax), Math.abs(by - ay)) / scale) || 1;
      for (let s = 0; s <= steps; s++) {
        mark(ax + ((bx - ax) * s) / steps, ay + ((by - ay) * s) / steps);
      }
    }
  }

  const distance = distanceToMarked(onRoute, width, height);
  const pixels: number[] = [];
  const opacity: number[] = [];
  for (let row = 0; row < height; row++) {
    const milesPerPixel = scale * milesPerUnit(top + (row + 0.5) * scale);
    for (let column = 0; column < width; column++) {
      const pixel = row * width + column;
      const miles = distance[pixel]! * milesPerPixel;
      const inside = smoothstep((CORRIDOR_MILES + FADE_MILES / 2 - miles) / FADE_MILES);
      const alpha = Math.round(inside * 255);
      if (alpha > 0) {
        pixels.push(pixel);
        opacity.push(alpha);
      }
    }
  }
  return { pixels: Uint32Array.from(pixels), opacity: Uint8Array.from(opacity) };
}

function smoothstep(t: number): number {
  const clamped = Math.min(1, Math.max(0, t));
  return clamped * clamped * (3 - 2 * clamped);
}

/**
 * Weighs the samples around each pixel by Laplace's natural neighbour method. Imagine adding
 * the pixel to a map divided between the samples, where each place belongs to its nearest one.
 * A sample's weight is the length of the border it would share with the pixel, divided by the
 * distance between them.
 *
 * Values change steadily from one sample to the next, with no flat patch around each sample,
 * so the boundaries between risk levels follow the weather and not the samples' layout. The
 * result never leaves the range of the samples, and a pixel on a sample shows exactly it.
 */
function weigh(samples: readonly Point[], pixels: Uint32Array, frame: Frame) {
  const neighbours = Math.min(NEIGHBOURS, samples.length);
  const sampleIndex = new Uint16Array(pixels.length * neighbours);
  const weight = new Float32Array(pixels.length * neighbours);

  const xs = Float64Array.from(samples, ([x]) => (x - frame.left) / frame.scale);
  const ys = Float64Array.from(samples, ([, y]) => (y - frame.top) / frame.scale);
  const nearby = new NearestSamples(xs, ys, Math.min(CANDIDATES, samples.length));
  const cell = new Cell();
  const shares: { sample: number; share: number }[] = [];

  for (let p = 0; p < pixels.length; p++) {
    const x = (pixels[p]! % frame.width) + 0.5;
    const y = Math.floor(pixels[p]! / frame.width) + 0.5;
    const start = p * neighbours;
    nearby.find(x, y);
    const closest = nearby.sample[0]!;
    if (nearby.squared[0]! < 0.5) {
      // The sample is inside this pixel.
      sampleIndex[start] = closest;
      weight[start] = 1;
      continue;
    }

    cell.reset(Math.sqrt(nearby.squared[nearby.count - 1]!) * 2);
    for (let n = 0; n < nearby.count; n++) {
      // A sample more than twice as far as the cell's furthest corner cannot touch the cell.
      if (nearby.squared[n]! >= 4 * cell.reachSquared()) break;
      const sample = nearby.sample[n]!;
      cell.cut(xs[sample]! - x, ys[sample]! - y, n);
    }

    shares.length = 0;
    let total = 0;
    cell.forEachBorder((n, length) => {
      const share = length / Math.sqrt(nearby.squared[n]!);
      shares.push({ sample: nearby.sample[n]!, share });
    });
    if (shares.length > neighbours) shares.sort((a, b) => b.share - a.share);
    const used = Math.min(shares.length, neighbours);
    for (let n = 0; n < used; n++) total += shares[n]!.share;
    for (let n = 0; n < used; n++) {
      sampleIndex[start + n] = shares[n]!.sample;
      weight[start + n] = shares[n]!.share / total;
    }
  }
  return { neighbours, sampleIndex, weight };
}

/** Finds the samples closest to a place, closest first. */
class NearestSamples {
  readonly sample: Int32Array;
  readonly squared: Float64Array;

  constructor(
    readonly xs: Float64Array,
    readonly ys: Float64Array,
    readonly count: number,
  ) {
    this.sample = new Int32Array(count);
    this.squared = new Float64Array(count);
  }

  find(x: number, y: number): void {
    const { xs, ys, sample, squared } = this;
    const last = this.count - 1;
    squared.fill(Infinity);
    for (let s = 0; s < xs.length; s++) {
      const distance = (xs[s]! - x) ** 2 + (ys[s]! - y) ** 2;
      if (distance >= squared[last]!) continue;
      let slot = last;
      while (slot > 0 && squared[slot - 1]! > distance) {
        squared[slot] = squared[slot - 1]!;
        sample[slot] = sample[slot - 1]!;
        slot--;
      }
      squared[slot] = distance;
      sample[slot] = s;
    }
  }
}

/** The area closer to a pixel than to any sample: a convex polygon around (0, 0). */
class Cell {
  #xs: number[] = [];
  #ys: number[] = [];
  /** Who is on the other side of the border from each corner to the next. -1 is nobody. */
  #across: number[] = [];

  reset(halfSide: number): void {
    this.#xs = [-halfSide, halfSide, halfSide, -halfSide];
    this.#ys = [-halfSide, -halfSide, halfSide, halfSide];
    this.#across = [-1, -1, -1, -1];
  }

  reachSquared(): number {
    let reach = 0;
    for (let i = 0; i < this.#xs.length; i++) {
      reach = Math.max(reach, this.#xs[i]! ** 2 + this.#ys[i]! ** 2);
    }
    return reach;
  }

  /** Removes the part that is closer to a sample at (x, y). */
  cut(x: number, y: number, sample: number): void {
    const [oldXs, oldYs, oldAcross] = [this.#xs, this.#ys, this.#across];
    const limit = (x * x + y * y) / 2;
    const past = (i: number) => oldXs[i]! * x + oldYs[i]! * y - limit;
    const xs: number[] = [];
    const ys: number[] = [];
    const across: number[] = [];
    for (let i = 0; i < oldXs.length; i++) {
      const next = (i + 1) % oldXs.length;
      const [a, b] = [past(i), past(next)];
      if (a <= 0) {
        xs.push(oldXs[i]!);
        ys.push(oldYs[i]!);
        across.push(oldAcross[i]!);
      }
      if (a <= 0 === b <= 0) continue;
      const share = a / (a - b);
      xs.push(oldXs[i]! + (oldXs[next]! - oldXs[i]!) * share);
      ys.push(oldYs[i]! + (oldYs[next]! - oldYs[i]!) * share);
      // The new border starts where the outline leaves the kept side.
      across.push(a <= 0 ? sample : oldAcross[i]!);
    }
    this.#xs = xs;
    this.#ys = ys;
    this.#across = across;
  }

  forEachBorder(visit: (sample: number, length: number) => void): void {
    for (let i = 0; i < this.#xs.length; i++) {
      if (this.#across[i]! < 0) continue;
      const next = (i + 1) % this.#xs.length;
      const length = Math.hypot(this.#xs[next]! - this.#xs[i]!, this.#ys[next]! - this.#ys[i]!);
      if (length > 0) visit(this.#across[i]!, length);
    }
  }
}
