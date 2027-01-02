import { defineConfig } from "@playwright/test";

// Bildschirmfotos für das Handbuch (0.9.4, TA-H08). Läuft gegen eine Übungsinstallation mit erfundenen Daten
// (scripts/uebung.sh anlegen): E2E_BASE_URL (Voreinstellung Port 8491), UEBUNG_PASSWORD (secrets-uebung/uebung_passwort).
// Nie gegen die echte Installation: Das Skript bricht ab, wenn die Seite nicht als „ÜBUNG“ gekennzeichnet ist.
export default defineConfig({
  testDir: "screenshots",
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: [["list"]],
  use: {
    baseURL: process.env.E2E_BASE_URL ?? "http://127.0.0.1:8491",
    locale: "de-DE",
    timezoneId: "Europe/Berlin",
    viewport: { width: 1280, height: 800 },
    deviceScaleFactor: 1,
    // Deutsche Browsersprache, damit auch Datumsfelder TT.MM.JJJJ zeigen
    launchOptions: {
      args: ["--lang=de-DE"],
      ...(process.env.E2E_CHROMIUM
        ? { executablePath: process.env.E2E_CHROMIUM }
        : {}),
    },
  },
});
