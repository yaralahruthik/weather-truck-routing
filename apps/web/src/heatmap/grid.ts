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

const NEIGHBOURS = 8;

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
 * Weighs each pixel's nearest samples by inverse distance. The weights reach zero at the
 * first sample left out (Franke and Little's method), so the picture has no seams where the
 * set of nearest samples changes, and a pixel on a sample shows exactly that sample.
 */
function weigh(samples: readonly Point[], pixels: Uint32Array, frame: Frame) {
  const neighbours = Math.min(NEIGHBOURS, samples.length);
  const sampleIndex = new Uint16Array(pixels.length * neighbours);
  const weight = new Float32Array(pixels.length * neighbours);

  const xs = Float64Array.from(samples, ([x]) => (x - frame.left) / frame.scale);
  const ys = Float64Array.from(samples, ([, y]) => (y - frame.top) / frame.scale);
  // The nearest samples so far, closest first, with one extra to set the radius.
  const nearest = new Int32Array(neighbours + 1);
  const nearestSquared = new Float64Array(neighbours + 1);

  for (let p = 0; p < pixels.length; p++) {
    const x = (pixels[p]! % frame.width) + 0.5;
    const y = Math.floor(pixels[p]! / frame.width) + 0.5;
    nearestSquared.fill(Infinity);
    for (let s = 0; s < xs.length; s++) {
      const squared = (xs[s]! - x) ** 2 + (ys[s]! - y) ** 2;
      if (squared >= nearestSquared[neighbours]!) continue;
      let slot = neighbours;
      while (slot > 0 && nearestSquared[slot - 1]! > squared) {
        nearestSquared[slot] = nearestSquared[slot - 1]!;
        nearest[slot] = nearest[slot - 1]!;
        slot--;
      }
      nearestSquared[slot] = squared;
      nearest[slot] = s;
    }

    const radius = Math.sqrt(nearestSquared[neighbours]!);
    let total = 0;
    for (let n = 0; n < neighbours; n++) {
      const distance = Math.max(Math.sqrt(nearestSquared[n]!), 1e-3);
      const reach = Number.isFinite(radius) ? Math.max(0, 1 - distance / radius) : 1;
      const w = (reach / distance) ** 2;
      sampleIndex[p * neighbours + n] = nearest[n]!;
      weight[p * neighbours + n] = w;
      total += w;
    }
    for (let n = 0; n < neighbours; n++) {
      const i = p * neighbours + n;
      // The total is zero only when every nearest sample is equally far away.
      weight[i] = total > 0 ? weight[i]! / total : 1 / neighbours;
    }
  }
  return { neighbours, sampleIndex, weight };
}
