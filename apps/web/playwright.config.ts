import { defineConfig, devices } from "@playwright/test";

const PORT = 4319;

/** Tests the production build. Run `pnpm build` first. Nothing here uses the network. */
export default defineConfig({
  testDir: "e2e",
  fullyParallel: true,
  forbidOnly: Boolean(process.env["CI"]),
  reporter: "list",
  use: { baseURL: `http://localhost:${PORT}`, trace: "retain-on-failure" },
  webServer: {
    command: `pnpm vite preview --port ${PORT} --strictPort`,
    port: PORT,
    reuseExistingServer: false,
  },
  projects: [
    { name: "chromium", use: devices["Desktop Chrome"] },
    {
      name: "firefox",
      use: {
        ...devices["Desktop Firefox"],
        // The map needs WebGL. Without a graphics card, as in CI, Firefox only offers it in a
        // window, so CI opens one on a virtual display.
        headless: !process.env["CI"],
        launchOptions: { firefoxUserPrefs: { "webgl.force-enabled": true } },
      },
    },
    { name: "webkit", use: devices["Desktop Safari"] },
    { name: "phone", use: devices["Pixel 7"] },
  ],
});
