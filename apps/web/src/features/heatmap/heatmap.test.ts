import { describe, expect, it } from "vitest";

import { parseHex, RISK_COLOURS, UNKNOWN_COLOUR } from "@/features/risk/colours";
import { RiskLevel, riskLevel } from "@/features/risk/risk";

import { distanceToMarked } from "./distance";
import { buildGrid, CORRIDOR_MILES } from "./grid";
import { milesPerUnit, project, unproject } from "./mercator";
import { HeatmapPainter, type View } from "./paint";
import { RiskScale } from "./risk-scale";
import type { Grid, LonLat, WeatherField } from "./types";

const DENVER: LonLat = [-104.99, 39.74];
const OMAHA: LonLat = [-95.94, 41.26];
const ROUTE: LonLat[] = [DENVER, [-100, 41], OMAHA];
const SAMPLES: LonLat[] = [
  DENVER,
  [-102.5, 40.4],
  [-100, 41],
  [-98, 41.1],
  OMAHA,
  [-104, 40.3],
  [-101, 40.5],
  [-99, 41.3],
  [-97, 41.4],
  [-97, 40.9],
];

function field(readings: Partial<Record<"wind" | "rain" | "snow", number[][]>>): WeatherField {
  const hours = Object.values(readings)[0]!.length;
  const values = (name: "wind" | "rain" | "snow") =>
    Float32Array.from(readings[name]?.flat() ?? Array<number>(hours * SAMPLES.length).fill(0));
  return {
    samples: SAMPLES,
    hours,
    values: { wind: values("wind"), rain: values("rain"), snow: values("snow") },
  };
}

const everywhere = (value: number) => SAMPLES.map(() => value);

function pixelAt(grid: Grid, [lon, lat]: LonLat): number {
  const [x, y] = project([lon, lat]);
  const [left, top] = project(grid.corners[0]);
  const [right, bottom] = project(grid.corners[2]);
  const column = Math.floor(((x - left) / (right - left)) * grid.width);
  const row = Math.floor(((y - top) / (bottom - top)) * grid.height);
  return row * grid.width + column;
}

function paintAt(weather: WeatherField, place: LonLat, view: Partial<View> = {}) {
  const grid = buildGrid({ samples: SAMPLES, routes: [ROUTE] });
  const painter = new HeatmapPainter(grid, weather);
  painter.paint({ layer: "risk", hour: 0, loadWeight: 20_000, ...view });
  const start = pixelAt(grid, place) * 4;
  return {
    rgb: Array.from(painter.image.subarray(start, start + 3)),
    alpha: painter.image[start + 3]!,
  };
}

const colourOf = (level: RiskLevel) => parseHex(RISK_COLOURS[level]);

describe("mercator", () => {
  it("round-trips a position", () => {
    const [lon, lat] = unproject(...project(DENVER));
    expect(lon).toBeCloseTo(DENVER[0], 9);
    expect(lat).toBeCloseTo(DENVER[1], 9);
  });

  it("knows that a degree of latitude is about 69 miles anywhere", () => {
    for (const lat of [25, 48]) {
      const [, south] = project([0, lat]);
      const [, north] = project([0, lat + 1]);
      expect((south - north) * milesPerUnit((south + north) / 2)).toBeCloseTo(69.17, 1);
    }
  });
});

describe("distanceToMarked", () => {
  it("matches a brute-force search", () => {
    const [width, height] = [23, 17];
    const marked = new Uint8Array(width * height);
    const points = [
      [2, 3],
      [20, 5],
      [11, 16],
    ] as const;
    for (const [x, y] of points) marked[y * width + x] = 1;
    const distance = distanceToMarked(marked, width, height);
    for (let y = 0; y < height; y++) {
      for (let x = 0; x < width; x++) {
        const expected = Math.min(...points.map(([px, py]) => Math.hypot(x - px, y - py)));
        expect(distance[y * width + x]).toBeCloseTo(expected, 4);
      }
    }
  });
});

describe("buildGrid", () => {
  const grid = buildGrid({ samples: SAMPLES, routes: [ROUTE] });

  it("gives every pixel weights that sum to 1", () => {
    for (let p = 0; p < grid.pixels.length; p += 97) {
      const start = p * grid.neighbours;
      const weights = grid.weight.slice(start, start + grid.neighbours);
      expect(weights.reduce((a, b) => a + b)).toBeCloseTo(1, 5);
      expect(Math.min(...weights)).toBeGreaterThanOrEqual(0);
    }
  });

  it("changes steadily between samples instead of holding each one's value around it", () => {
    // Samples on a square lattice whose values are their longitudes: a plane.
    const samples: LonLat[] = [];
    for (let lon = -101; lon <= -97; lon++) {
      for (let lat = 39; lat <= 43; lat++) samples.push([lon, lat]);
    }
    const route: LonLat[] = [
      [-100, 41],
      [-98, 41],
    ];
    const lattice = buildGrid({ samples, routes: [route] });
    for (let lon = -99.9; lon < -98; lon += 0.13) {
      const start = lattice.pixels.indexOf(pixelAt(lattice, [lon, 41.02])) * lattice.neighbours;
      let value = 0;
      for (let n = start; n < start + lattice.neighbours; n++) {
        value += lattice.weight[n]! * samples[lattice.sampleIndex[n]!]![0];
      }
      expect(Math.abs(value - lon)).toBeLessThan(0.02);
    }
  });

  it("covers the Corridor, fades at its edge and stops beyond it", () => {
    const opacityAt = (milesNorth: number) => {
      const place: LonLat = [ROUTE[1]![0], ROUTE[1]![1] + milesNorth / 69.17];
      const index = grid.pixels.indexOf(pixelAt(grid, place));
      return index < 0 ? 0 : grid.opacity[index]!;
    };
    expect(opacityAt(0)).toBe(255);
    expect(opacityAt(CORRIDOR_MILES - 8)).toBe(255);
    expect(opacityAt(CORRIDOR_MILES)).toBeGreaterThan(60);
    expect(opacityAt(CORRIDOR_MILES)).toBeLessThan(195);
    expect(opacityAt(CORRIDOR_MILES + 8)).toBe(0);
  });

  it("keeps a coast-to-coast picture within its size limit", () => {
    const long = buildGrid({
      samples: SAMPLES,
      routes: [
        [
          [-118.2, 34.1],
          [-74, 40.7],
        ],
      ],
    });
    expect(Math.max(long.width, long.height)).toBeLessThanOrEqual(1025);
  });
});

describe("RiskScale", () => {
  it.each([20_000, 32_000, 42_000])(
    "agrees with the rules away from the limits, at %i lb",
    (load) => {
      const scale = new RiskScale(load);
      const check = (name: "wind" | "rain" | "snow", top: number, edge: number) => {
        const { perStep, last, danger, colour } = scale[name];
        for (let value = 0; value < top; value += top / 997) {
          const level = (v: number) =>
            riskLevel(
              name === "wind" ? v : 0,
              name === "rain" ? v : 0,
              name === "snow" ? v : 0,
              load,
            );
          if (level(value - edge) !== level(value + edge)) continue;
          const index = Math.min(last, Math.round(value * perStep));
          expect([danger[index], colour[index]]).toEqual([level(value), level(value)]);
        }
      };
      check("wind", 80, 0.9);
      check("rain", 2, 0.012);
      check("snow", 6, 0.06);
    },
  );

  it("fits its colours in one byte each", () => {
    expect(new RiskScale(42_000).palette.length / 4).toBeLessThanOrEqual(256);
  });
});

describe("HeatmapPainter", () => {
  it("shows a sample's own level at the sample", () => {
    const wind = everywhere(10);
    wind[2] = 50;
    const weather = field({ wind: [wind] });
    expect(paintAt(weather, SAMPLES[2]!).rgb).toEqual(colourOf(RiskLevel.Severe));
    expect(paintAt(weather, DENVER).rgb).toEqual(colourOf(RiskLevel.Low));
  });

  it("mixes two levels only next to the limit between them", () => {
    const at = (mph: number) => paintAt(field({ wind: [everywhere(mph)] }), DENVER).rgb;
    const [low, moderate] = [colourOf(RiskLevel.Low), colourOf(RiskLevel.Moderate)];
    expect(at(24)).toEqual(low);
    expect(at(26)).toEqual(moderate);
    const red = (rgb: ArrayLike<number>) => rgb[0]!;
    expect(red(at(24.8))).toBeLessThan((red(low) + red(moderate)) / 2);
    expect(red(at(25.2))).toBeGreaterThan((red(low) + red(moderate)) / 2);
  });

  it("applies the load rules", () => {
    const weather = field({ wind: [everywhere(50)] });
    expect(paintAt(weather, DENVER, { loadWeight: 30_000 }).rgb).toEqual(colourOf(3));
    expect(paintAt(weather, DENVER, { loadWeight: 30_001 }).rgb).toEqual(colourOf(4));
  });

  it("blends the weather between hours, then classifies it", () => {
    // Halfway from 20 to 74 mph is 47, which is Severe. Averaging the levels would give High.
    const weather = field({ wind: [everywhere(20), everywhere(74)] });
    expect(paintAt(weather, DENVER, { hour: 0.5 }).rgb).toEqual(colourOf(RiskLevel.Severe));
  });

  it("takes the worst condition", () => {
    const weather = field({ wind: [everywhere(30)], snow: [everywhere(2.5)] });
    expect(paintAt(weather, DENVER).rgb).toEqual(colourOf(RiskLevel.Severe));
  });

  it("holds the first and last hours outside the forecast", () => {
    const weather = field({ wind: [everywhere(10), everywhere(60)] });
    expect(paintAt(weather, DENVER, { hour: -3 }).rgb).toEqual(colourOf(RiskLevel.Low));
    expect(paintAt(weather, DENVER, { hour: 99 }).rgb).toEqual(colourOf(RiskLevel.NoTravel));
  });

  it("never shows missing weather as Low", () => {
    const wind = everywhere(10);
    wind[0] = Number.NaN;
    const weather = field({ wind: [wind] });
    expect(paintAt(weather, DENVER).rgb).toEqual(parseHex(UNKNOWN_COLOUR));
    expect(paintAt(weather, OMAHA).rgb).toEqual(colourOf(RiskLevel.Low));
  });

  it("deepens a single condition's colour with its strength", () => {
    const weather = field({ rain: [everywhere(0.05), everywhere(0.9)] });
    const light = paintAt(weather, DENVER, { layer: "rain", hour: 0 });
    const heavy = paintAt(weather, DENVER, { layer: "rain", hour: 1 });
    expect(heavy.rgb[1]).toBeLessThan(light.rgb[1]!);
    expect(heavy.alpha).toBeGreaterThan(light.alpha);
  });
});
