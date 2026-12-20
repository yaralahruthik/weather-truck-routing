import { parseHex, RISK_COLOURS } from "@/features/risk/colours";
import { type Condition, RISK_LEVELS, riskLevel } from "@/features/risk/risk";

/** Low covers most of most trips, so it stays faint and lets the map show through. */
const OPACITY = [0.3, 0.62, 0.68, 0.72, 0.8] as const;
const LEVEL_COLOURS = RISK_LEVELS.map((level) => {
  const [red, green, blue] = parseHex(RISK_COLOURS[level]);
  return [red, green, blue, Math.round(OPACITY[level] * 255)];
});

interface Ruler {
  /** Readings are rounded to steps this small. */
  step: number;
  /** Every reading from here up has the same level. */
  top: number;
  /**
   * Neighbouring colours mix this close to a limit, so the edges look smooth. The mix is even
   * at the limit itself, and everywhere else the colour is exactly the level's own.
   */
  edge: number;
}

const RULERS: Record<Condition, Ruler> = {
  wind: { step: 0.1, top: 56, edge: 0.8 },
  rain: { step: 0.002, top: 1.02, edge: 0.01 },
  snow: { step: 0.01, top: 3.1, edge: 0.05 },
};
const MIX_STEPS = 8;

/** Looks up what one condition does to the risk. Use `Math.round(reading * perStep)`. */
interface Lookup {
  perStep: number;
  last: number;
  /** The level, or a value between two of them near a limit. */
  danger: Float32Array;
  /** Which colour of the palette to use. */
  colour: Uint8Array;
}

/**
 * The risk rules for one Load Weight as lookup tables. The heatmap applies the rules to every
 * pixel of every frame, and looking them up leaves time for soft edges.
 */
export class RiskScale {
  /** RGBA colours: the levels first, then the mixes. */
  readonly palette: Uint8Array;
  readonly wind: Lookup;
  readonly rain: Lookup;
  readonly snow: Lookup;

  constructor(readonly loadWeight: number) {
    const colours = [...LEVEL_COLOURS];
    this.wind = lookup(RULERS.wind, colours, (mph) => riskLevel(mph, 0, 0, loadWeight));
    this.rain = lookup(RULERS.rain, colours, (rate) => riskLevel(0, rate, 0, loadWeight));
    this.snow = lookup(RULERS.snow, colours, (rate) => riskLevel(0, 0, rate, loadWeight));
    this.palette = Uint8Array.from(colours.flat());
  }
}

function lookup(
  { step, top, edge }: Ruler,
  colours: number[][],
  levelAt: (reading: number) => number,
): Lookup {
  const last = Math.round(top / step);
  const danger = new Float32Array(last + 1);
  const colour = new Uint8Array(last + 1);
  for (let i = 0; i <= last; i++) {
    const reading = i * step;
    const levels = Array.from({ length: MIX_STEPS }, (_, n) =>
      levelAt(reading + edge * ((2 * n + 1) / MIX_STEPS - 1)),
    );
    const mean = levels.reduce((a, b) => a + b) / MIX_STEPS;
    danger[i] = mean;
    if (levels[0] === levels.at(-1)) {
      colour[i] = levels[0]!;
    } else {
      colour[i] = colours.length;
      colours.push(
        [0, 1, 2, 3].map((channel) =>
          Math.round(
            levels.reduce((sum, level) => sum + LEVEL_COLOURS[level]![channel]!, 0) / MIX_STEPS,
          ),
        ),
      );
    }
  }
  return { perStep: 1 / step, last, danger, colour };
}
