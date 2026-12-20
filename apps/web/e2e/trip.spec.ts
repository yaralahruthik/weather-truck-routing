import { expect, type Page, test } from "@playwright/test";

import { FakeApi } from "./fake-api";

async function choosePlace(page: Page, field: string, text: string, label: string) {
  await page.getByLabel(field).fill(text);
  await page.getByRole("option", { name: label }).click();
}

async function fillTrip(page: Page, load: string) {
  await choosePlace(page, "Origin", "chic", "Chicago, IL");
  await choosePlace(page, "Destination", "denv", "Denver, CO");
  await page.getByLabel("Departure").fill("2026-12-23T08:00");
  await page.getByLabel("Load weight (lb)").fill(load);
}

const compare = (page: Page) => page.getByRole("button", { name: "Compare routes" }).click();

test("plans a trip and explains the recommendation", async ({ page }) => {
  const api = await FakeApi.on(page);
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));

  await page.goto("/");
  await fillTrip(page, "32,000");
  await page.getByRole("button", { name: "10 miles" }).click();
  await compare(page);

  await expect(page.getByRole("heading", { name: "Take Route B" })).toBeVisible();
  await expect(page.getByText("no No Travel miles, against 500 on Route A")).toBeVisible();
  const routes = page.getByRole("region", { name: "Routes", exact: true });
  await expect(routes.getByText("Recommended")).toHaveCount(1);
  await expect(routes.getByText("15 h", { exact: true })).toBeVisible();
  await expect(routes.getByText("16 h 30 min", { exact: true })).toBeVisible();
  expect(Object.fromEntries(api.requests["trip-plan"]![0]!)).toEqual({
    departure: "2026-12-23T08:00",
    destinationLat: "39.74",
    destinationLon: "-104.99",
    loadWeightLb: "32000",
    originLat: "41.88",
    originLon: "-87.63",
    spacingMiles: "10",
  });
  expect(api.requests["corridor-weather"]![0]!.get("signature")).toBe("signed");

  // A reading close to a limit agrees with its level.
  await expect(page.getByRole("cell", { name: "Wind 24.6 mph" }).first()).toBeVisible();
  // ETAs use each Checkpoint's own clock.
  await expect(page.getByRole("cell", { name: /CST/ }).first()).toBeVisible();
  await expect(page.getByRole("cell", { name: /MST/ })).toBeVisible();

  // The slider moves by whole hours, and the heatmap has layers.
  await expect(page.getByText("Loading the heatmap…")).toBeHidden();
  await expect(page.getByText("at departure")).toBeVisible();
  await page.getByRole("slider").focus();
  await page.keyboard.press("ArrowRight");
  await expect(page.getByText("1 h after departure")).toBeVisible();
  await page.getByRole("button", { name: "Wind", exact: true }).click();
  await expect(page.getByText("In mph. Marks show where each risk level starts.")).toBeVisible();

  // A Checkpoint opens on the map.
  await page.getByRole("button", { name: "Show the checkpoint at 500 mi on the map" }).click();
  await expect(page.getByText("500 mi from start")).toBeVisible();

  // The link reopens the same Trip.
  await page.reload();
  await expect(page.getByRole("heading", { name: "Take Route B" })).toBeVisible();
  expect(errors).toEqual([]);
});

test("the logo leads home, and Back reopens the trip", async ({ page }) => {
  const api = await FakeApi.on(page);
  await page.goto("/");
  await fillTrip(page, "32,000");
  await page.getByLabel("Weather", { exact: true }).selectOption("crosswind");
  await compare(page);
  await expect(page.getByRole("heading", { name: "Take Route B" })).toBeVisible();
  await expect(page.getByText("Loading the heatmap…")).toBeHidden();
  await page.getByRole("button", { name: "Show the checkpoint at 500 mi on the map" }).click();
  await page.getByRole("slider").focus();
  await page.keyboard.press("End");
  await page.getByRole("button", { name: "Edit" }).click();
  const tripUrl = page.url();
  const banner = page.getByText("Simulated weather, not a forecast.");
  const markers = page.locator(".maplibregl-marker");
  await expect(banner).toBeVisible();
  await expect(markers).toHaveCount(4);

  const home = page.getByRole("link", { name: "Weather-aware truck routing, home" });
  expect((await home.boundingBox())!.height).toBeGreaterThanOrEqual(44);
  await home.click();
  await expect(page).toHaveURL("/");
  for (const field of ["Origin", "Destination", "Load weight (lb)"]) {
    await expect(page.getByLabel(field)).toHaveValue("");
  }
  await expect(page.getByLabel("Weather", { exact: true })).toHaveValue("live");
  await expect(banner).toBeHidden();
  await expect(markers).toHaveCount(0);
  await expect(page.locator(".maplibregl-popup")).toHaveCount(0);
  await expect(page.getByTestId("legend")).toBeHidden();
  await expect(page.getByRole("slider")).toBeHidden();
  await expect(page.getByText("Routes © TomTom")).toBeHidden();

  await page.goBack();
  await expect(page).toHaveURL(tripUrl);
  await expect(page.getByRole("heading", { name: "Take Route B" })).toBeVisible();
  await expect(banner).toBeVisible();
  await expect(markers).toHaveCount(4);
  await expect(page.getByText("at departure")).toBeVisible();
  // The answer was kept, so going back does not use the routing quota again.
  expect(api.requests["trip-plan"]).toHaveLength(1);
});

test("refuses a load that is not a number of pounds", async ({ page }) => {
  const api = await FakeApi.on(page);
  await page.goto("/");
  await fillTrip(page, ",");
  await compare(page);
  await expect(page.getByText("Use a whole number of pounds.")).toBeVisible();
  expect(api.requests["trip-plan"]).toHaveLength(0);
});

test("after a failure, new inputs are asked for once", async ({ page }) => {
  const api = await FakeApi.on(page);
  const message = "TomTom is not available right now. Try again later.";
  api.failure = { code: "provider_unavailable", message, fields: [] };
  await page.goto("/");
  await fillTrip(page, "32,000");
  await compare(page);
  await expect(page.getByText(message)).toBeVisible();

  api.failure = null;
  api.requests["trip-plan"]!.length = 0;
  await page.getByLabel("Load weight (lb)").fill("20,000");
  await compare(page);
  await expect(page.getByRole("heading", { name: "Take Route B" })).toBeVisible();
  expect(api.requests["trip-plan"]!.map((query) => query.get("loadWeightLb"))).toEqual(["20000"]);
});

test("missing weather withholds the recommendation until it is complete", async ({ page }) => {
  const api = await FakeApi.on(page);
  api.hasGap = true;
  await page.goto("/");
  await fillTrip(page, "32,000");
  await compare(page);
  await expect(page.getByRole("heading", { name: "No recommendation yet" })).toBeVisible();
  const legend = page.getByRole("list", { name: "Risk levels" });
  await expect(legend.getByText("Unknown")).toBeVisible();

  api.hasGap = false;
  await page.getByRole("button", { name: "Check the weather again" }).click();
  await expect(page.getByRole("heading", { name: "Take Route B" })).toBeVisible();
  await expect(legend.getByText("Unknown")).toBeHidden();
  expect(api.requests["corridor-weather"]).toHaveLength(2);
});

test("the legend never covers an open checkpoint", async ({ page }) => {
  const api = await FakeApi.on(page);
  // Unknown weather makes the legend wider.
  api.hasGap = true;
  await page.goto("/");
  await fillTrip(page, "32,000");
  await compare(page);
  await expect(page.getByText("Loading the heatmap…")).toBeHidden();

  const legend = page.getByTestId("legend");
  const popup = page.locator(".maplibregl-popup");
  const overlap = async () => {
    const [a, b] = [(await legend.boundingBox())!, (await popup.boundingBox())!];
    const across = Math.min(a.x + a.width, b.x + b.width) - Math.max(a.x, b.x);
    const down = Math.min(a.y + a.height, b.y + b.height) - Math.max(a.y, b.y);
    return across > 0 && down > 0;
  };
  for (const miles of ["0", "500", "1,000"]) {
    await page
      .getByRole("button", { name: `Show the checkpoint at ${miles} mi on the map` })
      .click();
    await expect(popup.getByText(`${miles} mi from start`)).toBeVisible();
    await expect.poll(overlap).toBe(false);
  }
  // Another layer changes the legend's size while the popup stays open.
  await page.getByRole("button", { name: "Wind", exact: true }).click();
  await expect.poll(overlap).toBe(false);
});

test("a click on the map opens the checkpoint there", async ({ page }) => {
  await FakeApi.on(page);
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/");
  await fillTrip(page, "32,000");
  await compare(page);
  await expect(page.getByText("Loading the heatmap…")).toBeHidden();

  // The table's popup shows where the checkpoint is: 12 pixels below its tip.
  const popup = page.locator(".maplibregl-popup");
  await page.getByRole("button", { name: "Show the checkpoint at 500 mi on the map" }).click();
  await expect(popup).toBeVisible();
  const { x, y, width, height } = (await popup.boundingBox())!;
  await popup.getByRole("button", { name: "Close popup" }).click();
  await expect(popup).toHaveCount(0);

  await page.mouse.click(x + width / 2, y + height + 12);
  await expect(popup.getByText("500 mi from start")).toBeVisible();
});

test("without WebGL only the map is missing", async ({ page }) => {
  await FakeApi.on(page);
  await page.addInitScript(() => {
    HTMLCanvasElement.prototype.getContext = () => null;
  });
  await page.goto("/");
  await expect(page.getByText("The map cannot run in this browser.")).toBeVisible();
  await fillTrip(page, "32,000");
  await compare(page);
  await expect(page.getByRole("heading", { name: "Take Route B" })).toBeVisible();
  await expect(page.getByRole("slider")).toBeVisible();
  await page.getByRole("button", { name: "Show the checkpoint at 500 mi on the map" }).click();
  await expect(page.getByRole("heading", { name: "Take Route B" })).toBeVisible();
});
