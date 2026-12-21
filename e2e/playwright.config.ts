import { defineConfig } from "@playwright/test";

// Läuft gegen einen frisch gestarteten Stack (compose.yaml) mit angelegtem Bootstrap-Admin.
// E2E_BASE_URL, E2E_ADMIN_USER, E2E_ADMIN_PASSWORD steuern das Ziel.
export default defineConfig({
  testDir: "tests",
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: [["list"]],
  use: {
    baseURL: process.env.E2E_BASE_URL ?? "http://127.0.0.1:8490",
    locale: "de-DE",
    timezoneId: "Europe/Berlin",
    launchOptions: process.env.E2E_CHROMIUM ? { executablePath: process.env.E2E_CHROMIUM } : {},
  },
});
