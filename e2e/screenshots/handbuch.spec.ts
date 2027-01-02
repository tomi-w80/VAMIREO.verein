import { expect, test, type Page } from "@playwright/test";
import { fileURLToPath } from "node:url";

/**
 * Bildschirmfotos der Kurzanleitungen (0.9.4, AB-1, TA-H08), nur aus einer Übungsinstallation mit erfundenen Daten.
 * Aufruf: UEBUNG_PASSWORD=… npm run screenshots  → legt die Bilder in docs/bilder ab.
 */
const PASSWORD = process.env.UEBUNG_PASSWORD ?? "";
const TARGET = fileURLToPath(new URL("../../docs/bilder/", import.meta.url));

interface Shot {
  file: string;
  user: string;
  path: string;
  /** Text, der vor dem Foto sichtbar sein muss */
  ready: string | RegExp;
  /** optional: Zeile der Liste anklicken und die Detailseite fotografieren */
  openFirstRow?: boolean;
}

const SHOTS: Shot[] = [
  {
    file: "uebersicht.png",
    user: "uebung.finanzen",
    path: "/app/",
    ready: /^Willkommen/,
  },
  {
    file: "mitglieder-liste.png",
    user: "uebung.mitglieder",
    path: "/app/mitglieder",
    ready: "Mitglieder und Kontakte",
  },
  {
    file: "mitglied-maske.png",
    user: "uebung.mitglieder",
    path: "/app/mitglieder",
    ready: "Mitglieder und Kontakte",
    openFirstRow: true,
  },
  {
    file: "beitraege-rechnungen.png",
    user: "uebung.abrechnung",
    path: "/app/abrechnung",
    ready: "Rechnungen",
  },
  {
    file: "beitraege-mahnungen.png",
    user: "uebung.abrechnung",
    path: "/app/abrechnung/mahnungen",
    ready: "Mahnungen",
  },
  {
    file: "finanzen-offene-posten.png",
    user: "uebung.finanzen",
    path: "/app/finanzen/offene-posten",
    ready: "Offene Posten",
  },
  {
    file: "finanzen-lastschriften.png",
    user: "uebung.finanzen",
    path: "/app/finanzen/lastschriften",
    ready: "Lastschriften",
  },
  {
    file: "buchhaltung-buchungen.png",
    user: "uebung.buchhaltung",
    path: "/app/finanzen/buchungen",
    ready: "Buchungen",
  },
  {
    file: "kassenpruefung-auswertungen.png",
    user: "uebung.kassenpruefung",
    path: "/app/finanzen/auswertungen",
    ready: "Auswertungen",
  },
];

async function login(page: Page, user: string) {
  await page.goto("/app/");
  // Schutz: nur in einer als Übung gekennzeichneten Installation fotografieren
  await expect(page.getByText("ÜBUNG – erfundene Daten").first()).toBeVisible();
  await page.getByRole("button", { name: "Lokales Konto" }).click();
  await page.getByLabel("Benutzername").fill(user);
  await page.getByLabel("Passwort", { exact: true }).fill(PASSWORD);
  await page.getByRole("button", { name: "Anmelden", exact: true }).click();
  await expect(page.getByLabel("Benutzername")).toBeHidden({ timeout: 15_000 });
}

test.beforeAll(() => {
  if (!PASSWORD)
    throw new Error("UEBUNG_PASSWORD fehlt (Passwort der Übungskonten).");
});

for (const shot of SHOTS) {
  test(`Bildschirmfoto ${shot.file}`, async ({ page }) => {
    await login(page, shot.user);
    await page.goto(shot.path);
    await expect(
      page.getByRole("heading", { level: 1, name: shot.ready }).first(),
    ).toBeVisible();
    if (shot.openFirstRow) {
      await page.locator("table tbody tr a").first().click();
      await expect(
        page.getByRole("heading", { level: 1 }).first(),
      ).toBeVisible();
    }
    await page.waitForLoadState("networkidle");
    // Immer vom Seitenanfang: Übungsband, Überschrift und Reiter sollen sichtbar sein
    await page.evaluate(() => {
      window.scrollTo(0, 0);
      for (const el of document.querySelectorAll<HTMLElement>("*"))
        if (el.scrollTop > 0) el.scrollTop = 0;
    });
    await expect(
      page.getByText("ÜBUNG – erfundene Daten").first(),
    ).toBeVisible();
    await page.screenshot({ path: `${TARGET}${shot.file}` });
  });
}
