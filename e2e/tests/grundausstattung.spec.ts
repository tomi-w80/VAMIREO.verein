/**
 * Grundausstattung 0.1.0: Anmeldung, Zwei-Faktor-Pflicht, Sys-Gliederung (TA §5.1), Organisation,
 * VAMIREO-Anwendungen, Benachrichtigungen und Barrierefreiheit (axe). Nur fiktive Daten.
 */
import AxeBuilder from "@axe-core/playwright";
import { readFileSync } from "node:fs";
import { expect, test, type Page } from "@playwright/test";
import { totp } from "./totp";

const ADMIN = process.env.E2E_ADMIN_USER ?? "admin";
const ADMIN_PW = process.env.E2E_ADMIN_PASSWORD ?? "";
const ORIGIN = new URL(process.env.E2E_BASE_URL ?? "http://127.0.0.1:8490").origin;
const ORIGINAL_LOGO = new URL("../../assets/branding/vamireo-verein-logo-original.webp", import.meta.url);

test.describe.configure({ mode: "serial" });
let secret = "";
let recovery: string[] = [];

function watchProblems(page: Page) {
  const problems: string[] = [];
  page.on("console", (m) => {
    if (m.type() === "error" && !m.text().startsWith("Failed to load resource")) problems.push(m.text());
  });
  page.on("request", (r) => {
    const url = new URL(r.url());
    if (url.protocol.startsWith("http") && url.origin !== ORIGIN) problems.push(`Externe Anfrage: ${r.url()}`);
  });
  return problems;
}

async function axe(page: Page, label: string) {
  const result = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
    .analyze();
  expect(result.violations.map((v) => `${label}: ${v.id} – ${v.nodes.map((n) => n.target.join(" ")).join(", ")}`)).toEqual(
    [],
  );
}

async function login(page: Page) {
  await page.goto("/app/");
  await page.getByRole("button", { name: "Lokales Konto" }).click();
  await page.getByLabel("Benutzername").fill(ADMIN);
  await page.getByLabel("Passwort", { exact: true }).fill(ADMIN_PW);
  await page.getByRole("button", { name: "Anmelden" }).click();
}

async function loginWithCode(page: Page) {
  await login(page);
  // Wiederherstellungscodes: der TOTP-Code eines Zeitfensters ist nur einmal verwendbar
  await page.getByLabel("Code").fill(recovery.shift()!);
  await page.getByRole("button", { name: "Bestätigen" }).click();
  await expect(page.getByRole("navigation", { name: "Systemverwaltung" })).toBeVisible();
}

test("Anmeldeseite: Original-Logo unverändert, keine externen Anfragen, barrierefrei", async ({ page }) => {
  const problems = watchProblems(page);
  await page.goto("/app/");
  await expect(page.getByRole("heading", { name: "Anmelden" })).toBeVisible();
  const logo = page.getByRole("img", { name: "VAMIREO.verein" });
  await expect(logo).toBeVisible();
  const res = await page.request.get((await logo.getAttribute("src"))!);
  expect(Buffer.from(await res.body()).equals(readFileSync(ORIGINAL_LOGO))).toBe(true);
  await axe(page, "Anmeldung");
  expect(problems).toEqual([]);
});

test("Administrator: Zwei-Faktor-Pflicht, danach direkt sys in der Pflichtgliederung (TA-P03, TA-N03, TA §5.1)", async ({
  page,
}) => {
  const problems = watchProblems(page);
  await login(page);
  await expect(page.getByRole("heading", { name: "Zwei-Faktor-Anmeldung einrichten" })).toBeVisible();
  await page.getByRole("button", { name: "Einrichtung starten" }).click();
  secret = (await page.locator("code").first().innerText()).trim();
  await page.getByLabel("Code aus der App").fill(totp(secret));
  await page.getByRole("button", { name: "Aktivieren" }).click();
  await expect(page.locator(".codes li")).toHaveCount(8);
  recovery = (await page.locator(".codes li").allInnerTexts()).map((c) => c.trim());
  await page.getByRole("button", { name: /Codes gesichert/ }).click();

  // Nur Verwaltungsrechte: Start im Systembereich
  await expect(page.getByRole("heading", { name: "Benutzer", exact: true })).toBeVisible();
  const sys = page.getByRole("navigation", { name: "Systemverwaltung" });
  const groups = await sys.locator("button.nav-group .nav-label").allInnerTexts();
  expect(groups).toEqual(["Benutzer und Rechte", "Organisation", "Anbindungen", "System", "Info"]);
  await axe(page, "Benutzer");
  // Kein fachlicher Menüpunkt ohne fachliche Rechte
  await page.getByRole("navigation", { name: "Anwendungen" }).getByRole("link", { name: "verein" }).click();
  const work = page.getByRole("navigation", { name: "Hauptnavigation" });
  await expect(work.getByRole("link")).toHaveCount(1);
  expect(problems).toEqual([]);
});

test("Organisation: Stammdaten mit Prüfung der Gläubiger-ID, Name erscheint in der Kopfzeile (TA-O01, V-R-01)", async ({
  page,
}) => {
  await loginWithCode(page);
  await page.goto("/app/admin/organisation");
  await expect(page.getByRole("heading", { name: "Organisation", level: 1 })).toBeVisible();
  await page.getByLabel("Name", { exact: true }).fill("Musterverein Testhausen e. V.");
  await page.getByLabel("Gläubiger-Identifikationsnummer").fill("DE00ZZZ09999999999");
  await page.getByRole("button", { name: "Speichern" }).click();
  await expect(page.getByText("Prüfziffer", { exact: false }).first()).toBeVisible();
  await page.getByLabel("Gläubiger-Identifikationsnummer").fill("DE98 ZZZ0 9999 9999 99");
  await page.getByRole("button", { name: "Speichern" }).click();
  await expect(page.getByText("Gespeichert.")).toBeVisible();
  await expect(page.getByRole("banner").getByText("Musterverein Testhausen e. V.")).toBeVisible();
  await axe(page, "Organisation");
});

test("Einstellungen: VAMIREO-Anwendungen als Liste, nur https, Link öffnet neuen Tab (TA-Q01–Q04)", async ({ page }) => {
  await loginWithCode(page);
  await page.goto("/app/admin/einstellungen");
  const first = page.getByRole("listitem", { name: "Anwendung 1" });
  await first.getByLabel("Adresse").fill("http://doku.example.org");
  await page.getByRole("button", { name: "Speichern" }).click();
  await expect(first.locator(".error")).toBeVisible();
  await first.getByLabel("Adresse").fill("https://doku.example.org");
  await page.getByRole("button", { name: "Speichern" }).click();
  await expect(page.getByText("Gespeichert. Die Einstellungen gelten ab sofort.")).toBeVisible();
  const link = page.getByRole("navigation", { name: "Weitere VAMIREO-Anwendungen" }).getByRole("link");
  await expect(link).toHaveCount(1);
  await expect(link).toHaveAttribute("target", "_blank");
  await expect(link).toHaveAttribute("rel", /noopener/);
  await axe(page, "Einstellungen");
});

test("Versandprotokoll, Benachrichtigungen und Info sind erreichbar und barrierefrei", async ({ page }) => {
  await loginWithCode(page);
  await page.goto("/app/admin/e-mail/protokoll");
  await expect(page.getByRole("heading", { name: "Versandprotokoll" })).toBeVisible();
  await axe(page, "Versandprotokoll");
  await page.goto("/app/benachrichtigungen");
  await expect(page.getByRole("heading", { name: "Benachrichtigungen" })).toBeVisible();
  await axe(page, "Benachrichtigungen");
  await page.goto("/app/admin/software-info");
  await expect(page.getByRole("heading", { name: /Software-Info/ })).toBeVisible();
  await axe(page, "Software-Info");
  // Dunkler Modus: gleiche Prüfung (TA-F02, TA-D01)
  await page.evaluate(() => document.documentElement.setAttribute("data-theme", "dark"));
  await axe(page, "Software-Info dunkel");
});
