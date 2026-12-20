import { buildGrid } from "./grid";
import type { Grid, GridInput } from "./types";

/** Builds grids off the main thread, so that a new Trip never freezes the map. */
self.addEventListener("message", ({ data }: MessageEvent<GridInput>) => {
  const grid = buildGrid(data);
  post(grid, [
    grid.pixels.buffer,
    grid.opacity.buffer,
    grid.sampleIndex.buffer,
    grid.weight.buffer,
  ] as ArrayBuffer[]);
});

function post(grid: Grid, transfer: Transferable[]): void {
  self.postMessage(grid, { transfer });
}
