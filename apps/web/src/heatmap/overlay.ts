import type { CanvasSource, Map as MapLibreMap } from "maplibre-gl";

import { HeatmapPainter, type View } from "./paint";
import type { Grid, GridInput, LonLat, WeatherField } from "./types";

const ID = "weather-heatmap";

/**
 * Shows a WeatherField on the map. It paints into a small canvas that MapLibre stretches
 * over the Corridor, and uploads that canvas only when the picture has changed.
 */
export class HeatmapOverlay {
  readonly #map: MapLibreMap;
  readonly #beforeLayer: string;
  #worker: Worker | null = null;
  #painter: HeatmapPainter | null = null;
  #image: ImageData | null = null;
  #context: CanvasRenderingContext2D | null = null;

  /** The map's style must have loaded. The heatmap is drawn beneath `beforeLayer`. */
  constructor(map: MapLibreMap, beforeLayer: string) {
    this.#map = map;
    this.#beforeLayer = beforeLayer;
    // MapLibre skips uploads while the picture is off screen, so catch up afterwards.
    map.on("moveend", this.#upload);
  }

  /** Resolves once the field is ready to paint, or to false if another field replaced it. */
  async show(field: WeatherField, routes: GridInput["routes"], view: () => View): Promise<boolean> {
    this.clear();
    const worker = new Worker(new URL("./worker.ts", import.meta.url), { type: "module" });
    this.#worker = worker;
    const grid = await new Promise<Grid>((resolve, reject) => {
      worker.addEventListener("message", ({ data }: MessageEvent<Grid>) => resolve(data));
      worker.addEventListener("error", ({ message }) => reject(new Error(message)));
      worker.postMessage({ samples: field.samples, routes } satisfies GridInput);
    }).finally(() => worker.terminate());
    if (this.#worker !== worker) return false;
    this.#worker = null;

    const canvas = document.createElement("canvas");
    canvas.width = grid.width;
    canvas.height = grid.height;
    // The canvas is written by hand and read back for upload, so keep it off the GPU.
    this.#context = canvas.getContext("2d", { willReadFrequently: true });
    this.#painter = new HeatmapPainter(grid, field);
    this.#image = new ImageData(this.#painter.image, grid.width, grid.height);
    this.paint(view());
    this.#addLayer(canvas, grid.corners);
    return true;
  }

  paint(view: View): void {
    if (!this.#painter || !this.#context || !this.#image) return;
    this.#painter.paint(view);
    this.#context.putImageData(this.#image, 0, 0);
    this.#upload();
  }

  clear(): void {
    // A worker that is still running belongs to a field that is no longer wanted.
    this.#worker = null;
    this.#painter = null;
    this.#image = null;
    this.#context = null;
    if (this.#map.getLayer(ID)) this.#map.removeLayer(ID);
    if (this.#map.getSource(ID)) this.#map.removeSource(ID);
  }

  #addLayer(canvas: HTMLCanvasElement, corners: Grid["corners"]): void {
    this.#map.addSource(ID, {
      type: "canvas",
      canvas,
      animate: false,
      coordinates: corners.map(([lon, lat]: LonLat) => [lon, lat]) as [
        [number, number],
        [number, number],
        [number, number],
        [number, number],
      ],
    });
    this.#map.addLayer(
      { id: ID, type: "raster", source: ID, paint: { "raster-fade-duration": 0 } },
      this.#beforeLayer,
    );
  }

  readonly #upload = (): void => {
    const source = this.#map.getSource<CanvasSource>(ID);
    if (!source) return;
    // Playing for an instant is MapLibre's way to copy the canvas to the GPU exactly once.
    source.play();
    source.pause();
  };
}
