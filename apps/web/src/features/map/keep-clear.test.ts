import { expect, test } from "vitest";

import { type Box, moveIntoView } from "./keep-clear";

const MAP: Box = { left: 0, top: 0, right: 1000, bottom: 700 };
const LEGEND: Box = { left: 10, top: 10, right: 400, bottom: 120 };
const ZOOM: Box = { left: 960, top: 10, right: 990, bottom: 70 };

const popupAt = (left: number, top: number): Box => ({
  left,
  top,
  right: left + 270,
  bottom: top + 200,
});
const move = (popup: Box, map = MAP) => moveIntoView(popup, map, LEGEND, ZOOM);

test("leaves a popup alone when it is already clear", () => {
  expect(move(popupAt(300, 300))).toEqual([0, 0]);
  // Between the legend and the zoom buttons.
  expect(move(popupAt(500, 20))).toEqual([0, 0]);
});

test("takes the shorter way out from under the legend", () => {
  expect(move(popupAt(50, 100))).toEqual([0, 28]);
  expect(move(popupAt(390, 20))).toEqual([18, 0]);
});

test("clears the zoom buttons and the edges", () => {
  expect(move(popupAt(715, 60))).toEqual([0, 18]);
  expect(move(popupAt(900, 600))).toEqual([-178, -108]);
});

test("brings back a popup that is far outside the map", () => {
  expect(move(popupAt(-2000, 3000))).toEqual([2008, -2508]);
});

test("shows the top of the popup when the map is too small for all of it", () => {
  const map = { ...MAP, right: 440, bottom: 250 };
  const zoom = { ...ZOOM, left: 405, right: 435 };
  expect(moveIntoView(popupAt(50, 40), map, LEGEND, zoom)).toEqual([0, 88]);
});
