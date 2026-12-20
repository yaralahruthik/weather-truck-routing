import type { Map as MapLibreMap } from "maplibre-gl";

import { RISK_COLOURS, UNKNOWN_COLOUR } from "@/features/risk/colours";
import { LEVEL_SYMBOLS, UNKNOWN_SYMBOL } from "@/features/risk/labels";
import { RISK_LEVELS, type RiskLevel, RiskLevel as Level } from "@/features/risk/risk";

const SIZE = 20;
const PIXEL_RATIO = 2;

export const iconName = (level: RiskLevel | null): string => `level-${level ?? "unknown"}`;

/** Discs marked with a letter, so a Checkpoint's level does not depend on its colour. */
export function addLevelIcons(map: MapLibreMap): void {
  for (const level of RISK_LEVELS) {
    const darkText = level === Level.Moderate || level === Level.Low || level === Level.High;
    add(map, iconName(level), RISK_COLOURS[level], LEVEL_SYMBOLS[level], darkText);
  }
  add(map, iconName(null), UNKNOWN_COLOUR, UNKNOWN_SYMBOL, false);
}

function add(map: MapLibreMap, name: string, fill: string, symbol: string, darkText: boolean) {
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = SIZE * PIXEL_RATIO;
  const context = canvas.getContext("2d")!;
  context.scale(PIXEL_RATIO, PIXEL_RATIO);
  const centre = SIZE / 2;
  context.beginPath();
  context.arc(centre, centre, centre - 1.5, 0, 2 * Math.PI);
  context.fillStyle = fill;
  context.fill();
  context.lineWidth = 2;
  context.strokeStyle = "#ffffff";
  context.stroke();
  context.font = "700 11px system-ui, sans-serif";
  context.textAlign = "center";
  context.textBaseline = "middle";
  context.fillStyle = darkText ? "#14212b" : "#ffffff";
  context.fillText(symbol, centre, centre + 0.75);
  map.addImage(name, context.getImageData(0, 0, canvas.width, canvas.height), {
    pixelRatio: PIXEL_RATIO,
  });
}
