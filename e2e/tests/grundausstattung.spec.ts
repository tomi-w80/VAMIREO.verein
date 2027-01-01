/**
 * Grundausstattung 0.1.0: Anmeldung, Zwei-Faktor-Pflicht, Sys-Gliederung (TA §5.1), Organisation,
 * VAMIREO-Anwendungen, Benachrichtigungen und Barrierefreiheit (axe). Nur fiktive Daten.
 */
import AxeBuilder from "@axe-core/playwright";
import { readFileSync } from "node:fs";
import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import { totp } from "./totp";

const ADMIN = process.env.E2E_ADMIN_USER ?? "admin";
const ADMIN_PW = process.env.E2E_ADMIN_PASSWORD ?? "";
const ORIGIN = new URL(process.env.E2E_BASE_URL ?? "http://127.0.0.1:8490").origin;
// E-Mail-Simulation (Mailpit): SMTP-Server aus Sicht des Backends und Web-API aus Sicht des Tests
const SMTP_HOST = process.env.E2E_SMTP_HOST ?? "127.0.0.1";
const MAILPIT = process.env.E2E_MAILPIT_URL ?? "http://127.0.0.1:18025";
const ORIGINAL_LOGO = new URL("../../assets/branding/vamireo-verein-logo-original.webp", import.meta.url);

test.describe.configure({ mode: "serial" });
let secret = "";
let recovery: string[] = [];
let lastTotpStep = 0;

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

/**
 * Anmeldung absenden. nginx begrenzt Anmeldungen je Adresse (10 je Minute, Spitze 10; Schutz vor Durchprobieren).
 * Da alle Tests nacheinander von derselben Adresse anmelden, wird bei „Zu viele Anfragen“ kurz gewartet und erneut
 * angemeldet – die Grenze selbst bleibt unverändert.
 */
async function submitLogin(page: Page, password: string) {
  // Während der Anfrage heißt die Schaltfläche „Anmeldung läuft …“; erledigt ist die Anmeldung erst, wenn das
  // Anmeldeformular verschwunden ist. Nach einem Fehler leert die Seite das Passwortfeld.
  const form = page.getByLabel("Benutzername");
  const limited = page.getByText("Zu viele Anfragen in kurzer Zeit", { exact: false });
  for (let attempt = 0; attempt < 10; attempt++) {
    await page.getByLabel("Passwort", { exact: true }).fill(password);
    await page.getByRole("button", { name: "Anmelden", exact: true }).click();
    await expect
      .poll(async () => ((await limited.isVisible()) ? "limited" : (await form.isVisible()) ? "pending" : "done"), {
        timeout: 15_000,
      })
      .not.toBe("pending");
    if (!(await limited.isVisible())) return;
    // Wartezeit zählt nicht gegen die Zeitgrenze des Tests
    test.info().setTimeout(test.info().timeout + 10_000);
    await page.waitForTimeout(7_000);
  }
  throw new Error("Anmeldung nach zehn Versuchen weiterhin gedrosselt");
}

async function login(page: Page) {
  await page.goto("/app/");
  await page.getByRole("button", { name: "Lokales Konto" }).click();
  await page.getByLabel("Benutzername").fill(ADMIN);
  await submitLogin(page, ADMIN_PW);
}

async function loginWithCode(page: Page) {
  await login(page);
  // Wiederherstellungscodes: der TOTP-Code eines Zeitfensters ist nur einmal verwendbar. Sind die acht Codes
  // aufgebraucht, wird auf das nächste noch nicht verwendete Zeitfenster gewartet.
  let code = recovery.shift();
  if (!code) {
    while (Math.floor(Date.now() / 30000) <= lastTotpStep) await page.waitForTimeout(500);
    lastTotpStep = Math.floor(Date.now() / 30000);
    code = totp(secret);
  }
  await page.getByLabel("Code").fill(code);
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
  lastTotpStep = Math.floor(Date.now() / 30000);
  await page.getByLabel("Code aus der App").fill(totp(secret));
  await page.getByRole("button", { name: "Aktivieren" }).click();
  await expect(page.locator(".codes li")).toHaveCount(8);
  recovery = (await page.locator(".codes li").allInnerTexts()).map((c) => c.trim());
  await page.getByRole("button", { name: /Codes gesichert/ }).click();

  // Nur Verwaltungsrechte: Start im Systembereich
  await expect(page.getByRole("heading", { name: "Benutzer", exact: true })).toBeVisible();
  const sys = page.getByRole("navigation", { name: "Systemverwaltung" });
  const groups = await sys.locator("button.nav-group .nav-label").allInnerTexts();
  expect(groups).toEqual(["Benutzer und Rechte", "Organisation", "Anbindungen", "Vereinseinstellungen", "System", "Info"]);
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
  await page.getByRole("button", { name: "Speichern", exact: true }).click();
  await expect(page.getByText("Prüfziffer", { exact: false }).first()).toBeVisible();
  await page.getByLabel("Gläubiger-Identifikationsnummer").fill("DE98 ZZZ0 9999 9999 99");
  await page.getByRole("button", { name: "Speichern", exact: true }).click();
  await expect(page.getByText("Gespeichert.")).toBeVisible();
  await expect(page.getByRole("banner").getByText("Musterverein Testhausen e. V.")).toBeVisible();
  await axe(page, "Organisation");
});

test("Einstellungen: VAMIREO-Anwendungen als Liste, nur https, Link öffnet neuen Tab (TA-Q01–Q04)", async ({ page }) => {
  await loginWithCode(page);
  await page.goto("/app/admin/einstellungen");
  const first = page.getByRole("listitem", { name: "Anwendung 1" });
  await first.getByLabel("Adresse").fill("http://doku.example.org");
  await page.getByRole("button", { name: "Speichern", exact: true }).click();
  await expect(first.locator(".error")).toBeVisible();
  await first.getByLabel("Adresse").fill("https://doku.example.org");
  await page.getByRole("button", { name: "Speichern", exact: true }).click();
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

// ------------------------------------------------------------------------------------ Phase 0.2: Mitglieder

const MV_USER = "mv.e2e";
const MV_START = "Start-Passwort-E2E-2026";
const MV_PW = "Mitglieder-Passwort-E2E-2026";
const WISO_FIXTURE = new URL("../../backend/tests/fixtures/wiso/mitglieder_fiktiv.csv", import.meta.url);
const LIST_FIXTURE = new URL(
  "../../backend/tests/fixtures/mitgliederliste/mitgliederliste_fiktiv.csv",
  import.meta.url,
);
// Frei erfundenes Briefpapier (mit WeasyPrint erzeugt, keine Vereinsdaten)
const LETTERHEAD_FIXTURE = new URL("../../backend/tests/fixtures/briefpapier/briefpapier_fiktiv.pdf", import.meta.url);

test("Vereinseinstellungen und fachliches Konto: Admin sieht keine Mitglieder (TA-A04, V-M-02, V-M-03)", async ({
  page,
}) => {
  await loginWithCode(page);
  await page.goto("/app/admin/verein");
  await expect(page.getByRole("heading", { name: "Vereinseinstellungen" })).toBeVisible();
  const sys = page.getByRole("navigation", { name: "Systemverwaltung" });
  await expect(sys.getByRole("link", { name: "Nummern und Zusatzfelder" })).toHaveAttribute("aria-current", "page");
  await page.getByLabel("Automatische Vergabe anbieten").check();
  await expect(page.getByLabel("Tausenderpunkt wie in WISO (10.081)")).toBeChecked(); // OE-08
  const range = page.getByRole("form", { name: "Mitgliedsnummernkreis" });
  await range.getByLabel("Nächste Nummer").fill("100");
  await range.getByRole("button", { name: "Speichern", exact: true }).click();
  await expect(page.getByText("Gespeichert.")).toBeVisible();
  await page.getByRole("row", { name: /INDIVIDUELL1\b/ }).getByRole("button", { name: "Bearbeiten" }).click();
  await page.getByLabel("Beschriftung").fill("Funktion im Verein");
  await page.getByRole("dialog").getByRole("button", { name: "Speichern", exact: true }).click();
  await expect(page.getByRole("row", { name: /Funktion im Verein/ })).toBeVisible();
  await axe(page, "Vereinseinstellungen");
  // Die Systemadministration hat keine fachlichen Rechte: kein Menüpunkt, Seite leitet um
  await expect(page.getByRole("link", { name: "Mitglieder und Kontakte" })).toHaveCount(0);

  // Fachliches Konto anlegen und Rolle Mitgliederverwaltung mit Begründung zuweisen
  await page.goto("/app/admin/benutzer");
  await page.getByRole("button", { name: "Lokales Konto anlegen" }).click();
  await page.getByLabel("Benutzername").fill(MV_USER);
  await page.getByLabel("Vorname").fill("Mia");
  await page.getByLabel("Nachname").fill("Mitgliedertest");
  await page.getByLabel("Startpasswort").fill(MV_START);
  await page.getByRole("dialog").getByRole("button", { name: "Anlegen" }).click();
  await page.getByRole("button", { name: "Rolle zuweisen" }).click();
  const dialog = page.getByRole("dialog", { name: "Rolle zuweisen" });
  await dialog.getByLabel("Rolle").selectOption({ label: "Mitgliederverwaltung" });
  await dialog.getByLabel("Begründung").fill("E2E-Test, fiktive Daten");
  await dialog.getByRole("button", { name: "Zuweisen" }).click();
  await expect(page.getByRole("cell", { name: "Mitgliederverwaltung" })).toBeVisible();
  // Zweite Rolle für Phase 0.3: Beitragsverwaltung
  await page.getByRole("button", { name: "Rolle zuweisen" }).click();
  await dialog.getByLabel("Rolle").selectOption({ label: "Beitragsverwaltung" });
  await dialog.getByLabel("Begründung").fill("E2E-Test Beiträge, fiktive Daten");
  await dialog.getByRole("button", { name: "Zuweisen" }).click();
  await expect(page.getByRole("cell", { name: "Beitragsverwaltung" })).toBeVisible();
  // Dritte Rolle für Phase 0.3.1: Abrechnung (Rechnungsentwürfe prüfen und freigeben)
  await page.getByRole("button", { name: "Rolle zuweisen" }).click();
  await dialog.getByLabel("Rolle").selectOption({ label: "Abrechnung" });
  await dialog.getByLabel("Begründung").fill("E2E-Test Abrechnung, fiktive Daten");
  await dialog.getByRole("button", { name: "Zuweisen" }).click();
  await expect(page.getByRole("cell", { name: "Abrechnung", exact: true })).toBeVisible();
});

async function loginMember(page: Page, password = MV_PW) {
  await page.goto("/app/");
  await page.getByRole("button", { name: "Lokales Konto" }).click();
  await page.getByLabel("Benutzername").fill(MV_USER);
  await submitLogin(page, password);
}

test("WISO-Import: Probelauf, ART-Zuordnung, Übernahme, Wiederholimport ohne Dubletten (AT-01, V-I-01–V-I-04)", async ({
  page,
}) => {
  const problems = watchProblems(page);
  await loginMember(page, MV_START);
  await page.getByLabel("Aktuelles Passwort").fill(MV_START);
  await page.getByLabel("Neues Passwort", { exact: true }).fill(MV_PW);
  await page.getByLabel("Neues Passwort wiederholen").fill(MV_PW);
  await page.getByRole("button", { name: "Passwort ändern" }).click();

  const work = page.getByRole("navigation", { name: "Hauptnavigation" });
  await work.getByRole("button", { name: "Mitglieder" }).click();
  await work.getByRole("link", { name: "Import", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Import", exact: true })).toBeVisible();
  await axe(page, "Import-Übersicht");
  await page.getByLabel("CSV-Datei").setInputFiles({
    name: "mitglieder_fiktiv.csv",
    mimeType: "text/csv",
    buffer: readFileSync(WISO_FIXTURE),
  });
  await page.getByRole("button", { name: "Hochladen und prüfen" }).click();
  await expect(page.getByRole("heading", { name: "mitglieder_fiktiv.csv" })).toBeVisible();
  // Noch keine Zuordnung: alle Zeilen „zu prüfen“, Übernahme nicht möglich
  await expect(page.getByRole("button", { name: "0 Einträge übernehmen" })).toBeDisabled();
  await page.getByLabel(/ART „Mitglied“/).selectOption({ label: "Mitglied, Person" });
  await page.getByLabel(/ART „Firma“/).selectOption({ label: "Kontakt ohne Mitgliedschaft, Organisation" });
  await page.getByRole("button", { name: "Probelauf aktualisieren" }).click();
  await expect(page.getByRole("button", { name: "4 Einträge übernehmen" })).toBeEnabled();
  await axe(page, "Import-Probelauf");
  await page.getByRole("button", { name: "4 Einträge übernehmen" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Bestätigen" }).click();
  await expect(page.getByText(/Übernommen am/)).toBeVisible();

  // Wiederholimport derselben Datei: alles unverändert
  await work.getByRole("link", { name: "Import", exact: true }).click();
  await page.getByLabel("CSV-Datei").setInputFiles({
    name: "mitglieder_fiktiv.csv",
    mimeType: "text/csv",
    buffer: readFileSync(WISO_FIXTURE),
  });
  await page.getByRole("button", { name: "Hochladen und prüfen" }).click();
  await expect(page.getByRole("button", { name: /4\s+unverändert/ })).toBeVisible();
  await expect(page.getByRole("button", { name: "0 Einträge übernehmen" })).toBeDisabled();
  expect(problems).toEqual([]);
});

test("Mitgliederliste und Mitgliedsmaske: Suche, Reiter, Speichern, Archivieren (V-M-01–V-M-03)", async ({ page }) => {
  const problems = watchProblems(page);
  await loginMember(page);
  const work = page.getByRole("navigation", { name: "Hauptnavigation" });
  await work.getByRole("button", { name: "Mitglieder" }).click();
  await work.getByRole("link", { name: "Mitglieder und Kontakte" }).click();
  await expect(page.getByRole("heading", { name: "Mitglieder und Kontakte" })).toBeVisible();
  await expect(page.getByText("3 Einträge")).toBeVisible();
  await axe(page, "Mitgliederliste");
  // WISO-Rückexport (V-I-06): Dialog barrierefrei, Datei im WISO-Spaltenaufbau
  await page.getByRole("button", { name: "WISO-Export" }).click();
  await axe(page, "WISO-Export");
  const [download] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("dialog").getByRole("button", { name: "Exportieren" }).click(),
  ]);
  expect(download.suggestedFilename()).toMatch(/^wiso-mitglieder-export-/);
  const exported = readFileSync((await download.path())!, "utf-8");
  expect(exported).toContain("DBINDEX");
  expect(exported).toContain("Ängström");
  await page.getByLabel("Suche").fill("Ängström");
  await expect(page.getByText("1 Eintrag")).toBeVisible();
  await page.getByRole("link", { name: "Ängström" }).click();
  await expect(page.getByRole("heading", { name: "Ängström, Jörg-Søren" })).toBeVisible();
  await page.getByLabel("Ort", { exact: true }).fill("Graz");
  await page.getByRole("button", { name: "Speichern", exact: true }).click();
  await expect(page.getByText("Gespeichert.")).toBeVisible();
  for (const tab of ["Mitgliedschaft", "Ansprechpartner", "Zusatzfelder", "Historie"]) {
    await page.getByRole("button", { name: tab, exact: true }).click();
    await axe(page, `Mitgliedsmaske ${tab}`);
  }
  await page.getByRole("button", { name: "Archivieren" }).click();
  await page.getByRole("dialog").getByLabel("Begründung").fill("E2E-Test");
  await page.getByRole("dialog").getByRole("button", { name: "Archivieren" }).click();
  await expect(page.getByText(/Archiviert am/)).toBeVisible();

  // Neues Mitglied mit Nummer aus dem Nummernkreis
  await page.goto("/app/mitglieder/neu");
  await page.getByLabel("Nachname").fill("Neumitglied");
  await page.getByLabel("Vorname").fill("Nora");
  await page.getByLabel("Familienstatus").selectOption({ label: "verheiratet (2)" });
  await expect(page.getByLabel("Format", { exact: true })).toHaveValue("default"); // OE-22: Vorgabe des Vereins
  await page.getByLabel("Nummer automatisch aus dem Nummernkreis vergeben").check();
  await page.getByRole("button", { name: "Anlegen" }).click();
  await expect(page.getByText("Nr. 100")).toBeVisible();
  await expect(page.getByLabel("Familienstatus")).toHaveValue("2");
  await expect(page.getByLabel("Format", { exact: true })).toHaveValue("default");
  await axe(page, "Mitgliedsmaske neu");
  // Dunkler Modus
  await page.evaluate(() => document.documentElement.setAttribute("data-theme", "dark"));
  await axe(page, "Mitgliedsmaske dunkel");
  expect(problems).toEqual([]);
});

// ------------------------------------------------------------------------------------ Phase 0.3: Beiträge

test("Beiträge: Pool mit Betrag, Zahlungsarten, Textbaustein-Vorschau, Zuordnung mit zzgl. Betrag (V-B-01–V-B-03)", async ({
  page,
}) => {
  const problems = watchProblems(page);
  await loginMember(page);
  const work = page.getByRole("navigation", { name: "Hauptnavigation" });
  await work.getByRole("button", { name: "Beiträge" }).click();
  await work.getByRole("link", { name: "Beiträge und Spenden" }).click();
  await expect(page.getByRole("heading", { name: "Beiträge und Spenden", level: 1 })).toBeVisible();

  for (const [name, amount] of [
    ["Normaltarif", "40,00"],
    ["Ermäßigt", "20,00"],
  ]) {
    await page.getByRole("button", { name: "Neuer Eintrag" }).click();
    const dlg = page.getByRole("dialog");
    await dlg.getByLabel("Bezeichnung").fill(name);
    await dlg.getByLabel("Betrag in €").fill(amount);
    await dlg.getByLabel("Gültig ab").fill("2020-01-01");
    await dlg.getByLabel("Ausschlussgruppe").fill("Grundbeitrag");
    if (name === "Ermäßigt") await axe(page, "Pooleintrag anlegen");
    await dlg.getByRole("button", { name: "Speichern", exact: true }).click();
    await expect(page.getByRole("row", { name: new RegExp(`${name}.*${amount} €`) })).toBeVisible();
  }
  await axe(page, "Beitragspool");

  await page.getByRole("button", { name: "Zahlungsarten", exact: true }).click();
  await expect(page.getByRole("row", { name: /Überweisung 30 Tage/ })).toBeVisible();
  await axe(page, "Zahlungsarten");

  await page.getByRole("button", { name: "Textbausteine", exact: true }).click();
  await page.getByRole("row", { name: /Standard/ }).getByRole("button", { name: "Bearbeiten" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Vorschau" }).click();
  await expect(page.getByText("Beispielverein e. V.")).toBeVisible();
  await axe(page, "Textbaustein mit Vorschau");
  await page.getByRole("dialog").getByRole("button", { name: "Abbrechen" }).click();

  // Zuordnung in der Mitgliedsmaske: Normaltarif 40 € zzgl. 10 € = 50 € zur nächsten Rechnung
  await work.getByRole("button", { name: "Mitglieder" }).click();
  await work.getByRole("link", { name: "Mitglieder und Kontakte" }).click();
  await page.getByLabel("Suche").fill("Neumitglied");
  await page.getByRole("link", { name: "Neumitglied" }).click();
  await page.getByRole("button", { name: "Beiträge & Spenden", exact: true }).click();
  await page.getByRole("button", { name: "Beitrag oder Spende zuordnen" }).click();
  const dlg = page.getByRole("dialog");
  await dlg.getByLabel("Beitrag/Spende aus dem Pool").selectOption({ label: "Normaltarif (40,00 €, Beitrag)" });
  await dlg.getByLabel("Zzgl. Betrag in €").fill("10,00");
  await dlg.getByLabel("Beginn").fill("2026-01-01");
  await dlg.getByLabel("Nächste Rechnung").fill("2027-01-01");
  await axe(page, "Zuordnung anlegen");
  await dlg.getByRole("button", { name: "Speichern", exact: true }).click();
  const row = page.getByRole("row", { name: /Normaltarif/ });
  await expect(row).toContainText("50,00 €");
  await expect(row).toContainText("Überweisung 30 Tage");
  // Zweiter Eintrag derselben Gruppe nur mit Begründung
  await page.getByRole("button", { name: "Beitrag oder Spende zuordnen" }).click();
  await dlg.getByLabel("Beitrag/Spende aus dem Pool").selectOption({ label: "Ermäßigt (20,00 €, Beitrag)" });
  await dlg.getByLabel("Beginn").fill("2026-06-01");
  await dlg.getByRole("button", { name: "Speichern", exact: true }).click();
  await expect(dlg.getByLabel("Begründung für die Überschneidung")).toBeVisible();
  await dlg.getByRole("button", { name: "Abbrechen" }).click();
  await axe(page, "Mitgliedsmaske Beiträge");
  expect(problems).toEqual([]);
});

test("Rechnungen: fällige Rechnung als Entwurf erzeugen, prüfen, freigeben (V-B-04, B-12)", async ({
  page,
}) => {
  const problems = watchProblems(page);
  const today = new Date().toLocaleDateString("sv-SE", { timeZone: "Europe/Berlin" });
  await loginMember(page);
  const work = page.getByRole("navigation", { name: "Hauptnavigation" });
  // „Nächste Rechnung“ der Zuordnung auf heute korrigieren, damit sie fällig ist
  await work.getByRole("button", { name: "Mitglieder" }).click();
  await work.getByRole("link", { name: "Mitglieder und Kontakte" }).click();
  await page.getByLabel("Suche").fill("Neumitglied");
  await page.getByRole("link", { name: "Neumitglied" }).click();
  await page.getByRole("button", { name: "Beiträge & Spenden", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Rechnungen" })).toBeVisible();
  await page.getByRole("row", { name: /Normaltarif/ }).getByRole("button", { name: "Korrigieren" }).click();
  const dlg = page.getByRole("dialog");
  await dlg.getByLabel("Nächste Rechnung").fill(today);
  await dlg.getByRole("button", { name: "Speichern", exact: true }).click();
  await expect(dlg).toBeHidden();

  await work.getByRole("button", { name: "Beiträge" }).click();
  await work.getByRole("link", { name: "Rechnungen", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Rechnungen", level: 1 })).toBeVisible();
  await expect(page.getByText(/Heute fällig, noch nicht erzeugt \(50,00 €\)/)).toBeVisible();
  await page.getByRole("button", { name: "Fällige jetzt erzeugen" }).click();
  await expect(page.getByText("1 Entwurf erzeugt.")).toBeVisible();
  const row = page.getByRole("row", { name: /Neumitglied/ });
  await expect(row).toContainText("50,00 €");
  await expect(row).toContainText("Entwurf");
  await axe(page, "Rechnungsentwürfe");

  await row.getByRole("checkbox").check();
  await page.getByRole("button", { name: "Ausgewählte freigeben (1)" }).click();
  await expect(page.getByText("1 freigegeben.")).toBeVisible();
  await page.getByRole("button", { name: "Freigegeben", exact: true }).click();
  const approved = page.getByRole("row", { name: /Neumitglied/ });
  await expect(approved).toContainText("freigegeben");
  await approved.getByRole("button", { name: "Verwerfen" }).click();
  await expect(page.getByRole("dialog", { name: "Rechnung verwerfen" })).toBeVisible();
  await axe(page, "Rechnung verwerfen");
  await page.getByRole("dialog").getByRole("button", { name: "Abbrechen" }).click();

  // Die Rechnung erscheint auch im Reiter des Mitglieds
  await approved.getByRole("link", { name: /Neumitglied/ }).click();
  await page.getByRole("button", { name: "Beiträge & Spenden", exact: true }).click();
  const invoices = page.locator(".card", { has: page.getByRole("heading", { name: "Rechnungen" }) });
  await expect(invoices.getByRole("row", { name: /Normaltarif/ })).toContainText("freigegeben");
  await axe(page, "Mitgliedsmaske Rechnungen");
  expect(problems).toEqual([]);
});

test("Beitrag nach Geschäftsjahr: Eintritt unterjährig wird anteilig berechnet (B-4)", async ({ page }) => {
  const problems = watchProblems(page);
  await loginMember(page);
  const work = page.getByRole("navigation", { name: "Hauptnavigation" });
  await work.getByRole("button", { name: "Beiträge" }).click();
  await work.getByRole("link", { name: "Beiträge und Spenden" }).click();
  await page.getByRole("button", { name: "Neuer Eintrag" }).click();
  const dlg = page.getByRole("dialog");
  await dlg.getByLabel("Bezeichnung").fill("Jahresbeitrag GJ");
  await dlg.getByLabel("Betrag in €").fill("36,00");
  await dlg.getByLabel("Gültig ab").fill("2020-01-01");
  await dlg.getByLabel("Abrechnung", { exact: true }).selectOption({ label: "nach Geschäftsjahr" });
  await dlg
    .getByLabel("Unterjähriger Beginn (z. B. Eintritt)")
    .selectOption({ label: "monatsweise – der angefangene Monat zählt voll" });
  await axe(page, "Pooleintrag nach Geschäftsjahr");
  await dlg.getByRole("button", { name: "Speichern", exact: true }).click();
  await expect(page.getByRole("row", { name: /Jahresbeitrag GJ/ })).toContainText("nach Geschäftsjahr");

  await work.getByRole("button", { name: "Mitglieder" }).click();
  await work.getByRole("link", { name: "Mitglieder und Kontakte" }).click();
  await page.getByLabel("Suche").fill("Neumitglied");
  await page.getByRole("link", { name: "Neumitglied" }).click();
  await page.getByRole("button", { name: "Beiträge & Spenden", exact: true }).click();
  await page.getByRole("button", { name: "Beitrag oder Spende zuordnen" }).click();
  await dlg.getByLabel("Beitrag/Spende aus dem Pool").selectOption({ label: "Jahresbeitrag GJ (36,00 €, Beitrag)" });
  await dlg.getByLabel("Beginn").fill("2026-08-15");
  await dlg.getByLabel("Nächste Rechnung").fill("2026-08-15");
  await dlg.getByRole("button", { name: "Speichern", exact: true }).click();
  await expect(dlg).toBeHidden();
  // 36 € × 5/12 (August bis Dezember) = 15 €, Zeitraum bis zum Ende des Geschäftsjahres
  const row = page.getByRole("row", { name: /Jahresbeitrag GJ/ });
  await expect(row).toContainText("15,00 €");
  await expect(row).toContainText("31.12.2026");
  await expect(row).toContainText("anteilig 5 von 12 Monaten");
  await axe(page, "Mitgliedsmaske anteiliger Beitrag");
  expect(problems).toEqual([]);
});

test("Vier-Augen-Prinzip: eigenes Recht, Schalter, keine Freigabe eigener Entwürfe (B-11)", async ({ page }) => {
  const problems = watchProblems(page);
  // Die Administration legt eine Rolle mit dem Recht an; sie selbst erhält es nicht (Regel 5)
  await loginWithCode(page);
  await page.goto("/app/admin/rollen");
  await page.getByRole("button", { name: "Neue Rolle" }).click();
  await page.getByLabel("Name").fill("Vorstand E2E");
  await page.getByRole("checkbox", { name: /billing\.settings/ }).check();
  await page.getByRole("button", { name: "Speichern", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Vorstand E2E", level: 2 })).toBeVisible();
  await expect(page.getByRole("link", { name: "Abrechnungseinstellungen" })).toHaveCount(0);
  await page.goto("/app/admin/benutzer");
  await page.getByRole("link", { name: /Mitgliedertest/ }).click();
  await page.getByRole("button", { name: "Rolle zuweisen" }).click();
  const dialog = page.getByRole("dialog", { name: "Rolle zuweisen" });
  await dialog.getByLabel("Rolle").selectOption({ label: "Vorstand E2E" });
  await dialog.getByLabel("Begründung").fill("E2E-Test Vier-Augen, fiktive Daten");
  await dialog.getByRole("button", { name: "Zuweisen" }).click();
  await expect(page.getByRole("cell", { name: "Vorstand E2E" })).toBeVisible();
  await page.context().clearCookies();

  await loginMember(page);
  const work = page.getByRole("navigation", { name: "Hauptnavigation" });
  await work.getByRole("button", { name: "Beiträge" }).click();
  await work.getByRole("link", { name: "Abrechnungseinstellungen" }).click();
  const box = page.getByLabel("Vier-Augen-Prinzip bei der Freigabe");
  await expect(box).not.toBeChecked(); // Voreinstellung: aus
  await expect(page.getByLabel("Abrechnungsbeginn (Stichtag)")).toHaveValue(""); // B-15: Voreinstellung leer
  await expect(page.getByLabel("Standardformat E-Rechnung")).toHaveValue("zugferd"); // OE-22: Voreinstellung
  await box.check();
  await page.getByRole("button", { name: "Speichern", exact: true }).click();
  await expect(page.getByText("Gespeichert.")).toBeVisible();
  await page.reload();
  await expect(page.getByLabel("Vier-Augen-Prinzip bei der Freigabe")).toBeChecked();
  await axe(page, "Abrechnungseinstellungen");

  // Von Hand erzeugte Entwürfe darf dieselbe Person nicht freigeben
  await work.getByRole("link", { name: "Rechnungen", exact: true }).click();
  await expect(page.getByText("Vier-Augen-Prinzip ist eingeschaltet")).toBeVisible();
  await page.getByRole("button", { name: "Fällige jetzt erzeugen" }).click();
  await expect(page.getByText(/Entw(urf|ürfe) erzeugt\./)).toBeVisible();
  const row = page.getByRole("row", { name: /Jahresbeitrag GJ/ }).first();
  await expect(row).toContainText("Freigabe durch andere Person");
  await expect(row.getByRole("button", { name: "Freigeben" })).toHaveCount(0);
  await expect(row.getByRole("checkbox")).toHaveCount(0);
  await axe(page, "Rechnungsentwürfe mit Vier-Augen-Prinzip");
  expect(problems).toEqual([]);
});

test("Festschreiben, Versand und Storno: Nummernkreis, Bankverbindung, Druckliste, Storno mit eigener Nummer (V-B-06, S-1, S-3, B-13)", async ({
  page,
}) => {
  const problems = watchProblems(page);
  const year = new Date().toLocaleDateString("sv-SE", { timeZone: "Europe/Berlin" }).slice(0, 4);
  // Anschrift und Bankverbindung des Vereins (Beispiel-IBAN aus Bankdokumentationen, kein echtes Konto)
  await loginWithCode(page);
  await page.goto("/app/admin/organisation");
  await page.getByLabel("Straße und Hausnummer").fill("Musterweg 1");
  await page.getByLabel("PLZ").fill("01234");
  await page.getByLabel("Ort", { exact: true }).fill("Testhausen");
  await page.getByLabel("IBAN").fill("DE00 0000 0000 0000 0000 00");
  await page.getByRole("button", { name: "Speichern", exact: true }).click();
  await expect(page.getByText("Die IBAN ist ungültig", { exact: false })).toBeVisible();
  await page.getByLabel("IBAN").fill("DE89 3704 0044 0532 0130 00");
  await page.getByRole("button", { name: "Speichern", exact: true }).click();
  await expect(page.getByText("Gespeichert.").first()).toBeVisible();
  await axe(page, "Organisation mit Bankverbindung");
  // Briefpapier und Ränder (S-4); Vorschau mit erfundenen Angaben
  const letterhead = page.getByRole("region", { name: "Briefpapier für Rechnungen" });
  await expect(letterhead).toContainText("Aktuell ist kein Briefpapier hinterlegt.");
  await letterhead.getByLabel("PDF auswählen").setInputFiles({
    name: "briefpapier_fiktiv.pdf",
    mimeType: "application/pdf",
    buffer: readFileSync(LETTERHEAD_FIXTURE),
  });
  await letterhead.getByRole("button", { name: "Briefpapier übernehmen" }).click();
  await expect(letterhead.getByText("Briefpapier übernommen.", { exact: false })).toBeVisible();
  await expect(letterhead).toContainText("Aktuell: briefpapier_fiktiv.pdf (1 Seite");
  const layout = letterhead.getByRole("form", { name: "Ränder in Millimetern" });
  await layout.getByLabel("Brieftext ab (Seite 1)").fill("60");
  await layout.getByRole("button", { name: "Ränder speichern" }).click();
  await expect(layout.getByText("40 mm", { exact: false })).toBeVisible();
  await layout.getByLabel("Brieftext ab (Seite 1)").fill("100");
  await layout.getByRole("button", { name: "Ränder speichern" }).click();
  await expect(layout.getByText("Gespeichert.")).toBeVisible();
  await expect(layout.getByLabel("Brieftext ab (Seite 1)")).toHaveValue("100");
  // Im Browser abrufen: Das Sitzungs-Cookie ist im Stack „Secure“ und geht nur aus der Seite mit
  const preview = await page.evaluate(async () => {
    const res = await fetch("/api/internal/v1/admin/letterhead/preview");
    const head = new TextDecoder().decode((await res.arrayBuffer()).slice(0, 5));
    return { status: res.status, type: res.headers.get("content-type"), head };
  });
  expect(preview).toEqual({ status: 200, type: "application/pdf", head: "%PDF-" });
  await axe(page, "Organisation mit Briefpapier");
  // Nummernkreise unter Vereinseinstellungen
  await page.goto("/app/admin/verein");
  await expect(page.getByRole("heading", { name: "Dokumenttypen und Rechnungsnummern" })).toBeVisible();
  await expect(page.getByText(`BR-${year}-00001`)).toBeVisible();
  await axe(page, "Vereinseinstellungen Nummernkreise");
  await page.context().clearCookies();

  await loginMember(page);
  const work = page.getByRole("navigation", { name: "Hauptnavigation" });
  await work.getByRole("button", { name: "Beiträge" }).click();
  await work.getByRole("link", { name: "Rechnungen", exact: true }).click();
  await page.getByRole("button", { name: "Freigegeben", exact: true }).click();
  const row = page.getByRole("row", { name: /Neumitglied/ }).first();
  await row.getByRole("button", { name: "Festschreiben" }).click();
  const confirm = page.getByRole("dialog", { name: "Bitte bestätigen" });
  await expect(confirm).toContainText("nur noch stornieren");
  await axe(page, "Festschreiben bestätigen");
  await confirm.getByRole("button", { name: "Bestätigen" }).click();
  await page.getByRole("button", { name: "Festgeschrieben", exact: true }).click();
  const fixed = page.getByRole("row", { name: new RegExp(`BR-${year}-00001`) });
  await expect(fixed).toContainText("festgeschrieben");
  await expect(fixed.getByRole("button", { name: "Verwerfen" })).toHaveCount(0);
  await axe(page, "Festgeschriebene Rechnungen");
  // PDF mit GiroCode (B-14), beim ersten Abruf archiviert
  const downloading = page.waitForEvent("download");
  await fixed.getByRole("link", { name: `PDF BR-${year}-00001 herunterladen` }).click();
  const download = await downloading;
  expect(download.suggestedFilename()).toBe(`BR-${year}-00001.pdf`);

  // Versand (B-13): Das Mitglied hat keine E-Mail-Adresse, also Druckliste für den Postversand
  await expect(page.getByRole("region", { name: "Versand" })).toContainText("1 über die Druckliste");
  await expect(fixed).toContainText("Rechnung noch nicht versendet");
  await fixed.getByRole("button", { name: "Versenden", exact: true }).click();
  const send = page.getByRole("dialog", { name: `Rechnung BR-${year}-00001 versenden` });
  await axe(page, "Rechnung versenden");
  await send.getByRole("button", { name: "Versenden" }).click();
  await expect(send).toBeHidden();
  await expect(fixed).toContainText("auf der Druckliste");
  await work.getByRole("link", { name: "Druckliste" }).click();
  const entry = page.getByRole("row", { name: new RegExp(`BR-${year}-00001`) });
  await expect(entry).toContainText("Nora Neumitglied");
  await axe(page, "Druckliste");
  const printing = page.waitForEvent("download");
  await page.getByRole("link", { name: "Sammel-PDF aller Einträge" }).click();
  expect((await printing).suggestedFilename()).toMatch(/^Druckliste-\d{4}-\d{2}-\d{2}\.pdf$/);
  await page.getByRole("button", { name: "Alle als versendet markieren" }).click();
  await page.getByRole("dialog", { name: "Bitte bestätigen" }).getByRole("button", { name: "Bestätigen" }).click();
  await expect(page.getByText("1 Eintrag als versendet markiert.")).toBeVisible();
  await expect(page.getByText("Die Druckliste ist leer.")).toBeVisible();
  await work.getByRole("link", { name: "Rechnungen", exact: true }).click();
  await page.getByRole("button", { name: "Festgeschrieben", exact: true }).click();
  await expect(fixed).toContainText("per Post versendet");
  await expect(fixed.getByRole("button", { name: "Erneut versenden" })).toBeVisible();

  await fixed.getByRole("button", { name: "Stornieren" }).click();
  const dlg = page.getByRole("dialog", { name: `Rechnung BR-${year}-00001 stornieren` });
  await dlg.getByRole("button", { name: "Stornieren" }).click();
  await expect(dlg.getByText("Bitte prüfen Sie die markierten Eingaben.")).toBeVisible();
  await dlg.getByLabel("Grund").fill("E2E-Test, fiktive Daten");
  await axe(page, "Rechnung stornieren");
  await dlg.getByRole("button", { name: "Stornieren" }).click();
  await expect(dlg).toBeHidden();
  await page.getByRole("button", { name: "Storniert", exact: true }).click();
  const cancelled = page.getByRole("row", { name: new RegExp(`BR-${year}-00001`) });
  await expect(cancelled).toContainText(`Storno ST-${year}-00001`);
  await expect(cancelled.getByRole("link", { name: `PDF ST-${year}-00001 herunterladen` })).toBeVisible();
  // Die Rechnung ging hinaus, also geht auch das Storno hinaus
  await expect(cancelled).toContainText("Storno noch nicht versendet");
  await cancelled.getByRole("button", { name: "Storno versenden" }).click();
  const sendStorno = page.getByRole("dialog", { name: `Storno ST-${year}-00001 versenden` });
  await sendStorno.getByRole("button", { name: "Versenden" }).click();
  await expect(sendStorno).toBeHidden();
  await expect(cancelled).toContainText("auf der Druckliste");
  expect(problems).toEqual([]);
});

test("Erlöse und Rechnung von Hand: Erlös anlegen, Entwurf mit Steuerausweis, bearbeiten, verwerfen (V-B-05, S-2)", async ({
  page,
}) => {
  const problems = watchProblems(page);
  await loginMember(page);
  const work = page.getByRole("navigation", { name: "Hauptnavigation" });
  await work.getByRole("button", { name: "Beiträge" }).click();
  await work.getByRole("link", { name: "Erlöse" }).click();
  await expect(page.getByRole("heading", { name: "Erlöse", level: 1 })).toBeVisible();
  await expect(page.getByText("Noch keine Erlöse hinterlegt.")).toBeVisible();
  // Erlös mit Umsatzsteuer
  await page.getByRole("button", { name: "Neuer Erlös" }).click();
  let dlg = page.getByRole("dialog", { name: "Neuer Erlös" });
  await dlg.getByLabel("Bezeichnung", { exact: true }).fill("Raummiete");
  await dlg.getByLabel("Einzelpreis netto in €").fill("40,00");
  await dlg.getByLabel("Mengeneinheit (optional)").fill("Stunde");
  // Ohne Vorauswahl: steuerpflichtig oder steuerfrei muss bewusst gewählt werden
  await dlg.getByRole("button", { name: "Speichern" }).click();
  await expect(dlg.getByText("Bitte wählen, ob der Erlös steuerpflichtig oder steuerfrei ist.")).toBeVisible();
  await dlg.getByLabel("Umsatzsteuer").selectOption("S");
  await dlg.getByLabel("Steuersatz in %").fill("19");
  await axe(page, "Erlös anlegen");
  await dlg.getByRole("button", { name: "Speichern" }).click();
  await expect(dlg).toBeHidden();
  // Steuerbefreiter Erlös braucht den Hinweis
  await page.getByRole("button", { name: "Neuer Erlös" }).click();
  dlg = page.getByRole("dialog", { name: "Neuer Erlös" });
  await dlg.getByLabel("Bezeichnung", { exact: true }).fill("Kursgebühr");
  await dlg.getByLabel("Einzelpreis netto in €").fill("50");
  await dlg.getByLabel("Umsatzsteuer").selectOption("E");
  await expect(dlg.getByText("Umsatzsteuer: 0 %")).toBeVisible();
  await dlg.getByRole("button", { name: "Speichern" }).click();
  await expect(dlg.getByText("Die steuerlichen Angaben sind unvollständig.")).toBeVisible();
  await dlg.getByLabel("Hinweis auf der Rechnung").fill("Steuerfrei nach § 4 Nr. 22 UStG");
  await dlg.getByRole("button", { name: "Speichern" }).click();
  await expect(dlg).toBeHidden();
  const room = page.getByRole("row", { name: /Raummiete/ });
  await expect(room).toContainText("19 % USt.");
  await expect(room).toContainText("47,60 €");
  await expect(page.getByRole("row", { name: /Kursgebühr/ })).toContainText("steuerfrei (0 %)");
  await axe(page, "Erlöse");

  // Rechnung von Hand
  await work.getByRole("link", { name: "Rechnungen", exact: true }).click();
  await page.getByRole("button", { name: "Neue Rechnung" }).click();
  dlg = page.getByRole("dialog", { name: "Neue Rechnung über Erlöse" });
  await dlg.getByLabel("Empfänger suchen (Name oder Mitgliedsnummer)").fill("Neumitglied");
  await dlg.getByRole("button", { name: /Nora Neumitglied/ }).click();
  await expect(dlg.getByText("Anderen Empfänger wählen")).toBeVisible();
  await dlg.getByLabel("Erlös hinzufügen").selectOption({ label: "Raummiete" });
  await dlg.getByRole("button", { name: "Position hinzufügen" }).click();
  await dlg
    .getByRole("group", { name: "Position 1" })
    .getByLabel(/^Menge/)
    .fill("2");
  await dlg.getByLabel("Erlös hinzufügen").selectOption({ label: "Kursgebühr" });
  await dlg.getByRole("button", { name: "Position hinzufügen" }).click();
  await dlg.getByLabel("Betreff (optional)").fill("Raummiete und Kurs");
  // Vorschau: 80,00 netto zu 19 % (15,20 USt.) + 50,00 steuerfrei = 145,20
  await expect(dlg.getByText("zzgl. 19 % USt. auf 80,00 €")).toBeVisible();
  await expect(dlg.getByRole("row", { name: /Gesamtbetrag/ })).toContainText("145,20 €");
  await axe(page, "Rechnung über Erlöse anlegen");
  await dlg.getByRole("button", { name: "Als Entwurf speichern" }).click();
  await expect(dlg).toBeHidden();

  await page.getByLabel("Dokumenttyp").selectOption("invoice");
  const row = page.getByRole("row", { name: /Raummiete und Kurs/ });
  await expect(row).toContainText("145,20 €");
  await expect(row).toContainText("netto 130,00 € + USt. 15,20 €");
  await expect(row).toContainText("Steuerfrei nach § 4 Nr. 22 UStG");
  await expect(row.getByRole("button", { name: "Neu berechnen" })).toHaveCount(0);
  // Vier-Augen-Prinzip (aus dem Test zuvor eingeschaltet): eigener Entwurf nicht selbst freigeben
  await expect(row).toContainText("Freigabe durch andere Person");
  await axe(page, "Rechnungen über Erlöse");

  await row.getByRole("button", { name: "Bearbeiten" }).click();
  dlg = page.getByRole("dialog", { name: "Rechnung über Erlöse bearbeiten" });
  await dlg
    .getByRole("group", { name: "Position 1" })
    .getByLabel(/^Menge/)
    .fill("3");
  await expect(dlg.getByRole("row", { name: /Gesamtbetrag/ })).toContainText("192,80 €");
  // E-Rechnung (0.3.8): Format und Käuferreferenz im Entwurf; erzeugt und geprüft wird erst beim Festschreiben
  await dlg.getByLabel("Format").selectOption({ label: "XRechnung (XML-Datei)" });
  await dlg.getByLabel("Käuferreferenz / Leitweg-ID").fill("991-00000-00");
  await axe(page, "Rechnung über Erlöse bearbeiten");
  await dlg.getByRole("button", { name: "Als Entwurf speichern" }).click();
  await expect(dlg).toBeHidden();
  await expect(row).toContainText("192,80 €");
  await row.getByRole("button", { name: "Bearbeiten" }).click();
  await expect(dlg.getByLabel("Format")).toHaveValue("xrechnung");
  await expect(dlg.getByLabel("Käuferreferenz / Leitweg-ID")).toHaveValue("991-00000-00");
  await dlg.getByRole("button", { name: "Abbrechen" }).click();
  await expect(dlg).toBeHidden();

  await row.getByRole("button", { name: "Verwerfen" }).click();
  const discard = page.getByRole("dialog", { name: "Rechnung verwerfen" });
  await expect(discard.getByText("Zeitraum erneut abrechnen")).toHaveCount(0);
  await discard.getByLabel("Grund").fill("E2E-Test, fiktive Daten");
  await discard.getByRole("button", { name: "Verwerfen" }).click();
  await expect(discard).toBeHidden();
  await page.getByRole("button", { name: "Verworfen", exact: true }).click();
  await expect(page.getByRole("row", { name: /Raummiete und Kurs/ })).toContainText(
    "E2E-Test, fiktive Daten",
  );
  // In Rechnungen verwendet: nur noch deaktivieren, nicht löschen
  await work.getByRole("link", { name: "Erlöse" }).click();
  await expect(
    page.getByRole("row", { name: /Raummiete/ }).getByRole("button", { name: "Löschen" }),
  ).toHaveCount(0);
  expect(problems).toEqual([]);
});

test("Mitgliederliste (CSV): Import mit Funktionen und IBAN, Reiter Funktionen und Bankverbindung (0.3.7)", async ({
  page,
}) => {
  const problems = watchProblems(page);
  await loginMember(page);
  const work = page.getByRole("navigation", { name: "Hauptnavigation" });
  await work.getByRole("button", { name: "Mitglieder" }).click();
  await work.getByRole("link", { name: "Import", exact: true }).click();
  await page.getByLabel("Importformat").selectOption({ label: "Mitgliederliste (CSV mit Kopfzeile)" });
  await page.getByLabel("CSV-Datei").setInputFiles({
    name: "mitgliederliste_fiktiv.csv",
    mimeType: "text/csv",
    buffer: readFileSync(LIST_FIXTURE),
  });
  await page.getByRole("button", { name: "Hochladen und prüfen" }).click();
  await expect(page.getByRole("heading", { name: "mitgliederliste_fiktiv.csv" })).toBeVisible();
  await expect(page.getByLabel(/Kategorie „Vorstand“/)).toHaveValue("create");
  await page.getByLabel(/Kategorie „Fördermitglied“/).selectOption({ label: "Nicht übernehmen" });
  await page.getByRole("button", { name: "Probelauf aktualisieren" }).click();
  await expect(page.getByRole("button", { name: "5 Einträge übernehmen" })).toBeEnabled();
  await axe(page, "Import Mitgliederliste");
  await page.getByRole("button", { name: "5 Einträge übernehmen" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Bestätigen" }).click();
  await expect(page.getByText(/Übernommen am/)).toBeVisible();

  // Mitglied öffnen: Ortsteil, Funktionen und Bankverbindung (IBAN maskiert, Anzeige auf Anforderung)
  await page.getByRole("link", { name: "Beispiel, Berta" }).click();
  await expect(page.getByLabel("Ortsteil")).toHaveValue("OT Probedorf");
  await page.getByRole("button", { name: "Funktionen", exact: true }).click();
  await expect(page.getByRole("cell", { name: "Vorstand" })).toBeVisible();
  await axe(page, "Reiter Funktionen");
  await page.getByRole("button", { name: "Bankverbindung", exact: true }).click();
  await expect(page.getByText("DE89 … 3000")).toBeVisible();
  await page.getByRole("button", { name: "IBAN anzeigen" }).click();
  await expect(page.getByText("DE89 3704 0044 0532 0130 00")).toBeVisible();
  await axe(page, "Reiter Bankverbindung");

  // Liste der Funktionen und Filter der Mitgliederliste
  await work.getByRole("link", { name: "Funktionen", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Funktionen", exact: true })).toBeVisible();
  await expect(page.getByRole("row", { name: /Ehrenmitglied/ })).toBeVisible();
  await axe(page, "Funktionen");
  await work.getByRole("link", { name: "Mitglieder und Kontakte" }).click();
  await page.getByLabel("Funktion (heute)").selectOption({ label: "Ehrenmitglied" });
  await expect(page.getByRole("status").filter({ hasText: /Eintr/ })).toHaveText(/^1 Eintrag\b/);
  expect(problems).toEqual([]);
});

test("Finanzen: Rolle zuweisen, Kasse anlegen, Kassenbuch mit Storno, offene Posten (0.4.0, K-1, K-2)", async ({
  page,
}) => {
  const problems = watchProblems(page);
  // Rolle „Finanzen“ entsteht beim Update automatisch, wird aber nicht automatisch vergeben
  await loginWithCode(page);
  await page.goto("/app/admin/benutzer");
  await page.getByRole("link", { name: /Mitgliedertest/ }).click();
  await page.getByRole("button", { name: "Rolle zuweisen" }).click();
  const dialog = page.getByRole("dialog", { name: "Rolle zuweisen" });
  await dialog.getByLabel("Rolle").selectOption({ label: "Finanzen" });
  await dialog.getByLabel("Begründung").fill("E2E-Test Finanzen, fiktive Daten");
  await dialog.getByRole("button", { name: "Zuweisen" }).click();
  await expect(page.getByRole("cell", { name: "Finanzen", exact: true })).toBeVisible();
  // Die Administration selbst sieht keine Finanzen (Regel 5)
  await expect(page.getByRole("link", { name: "Konten und Kassen" })).toHaveCount(0);
  await page.context().clearCookies();

  await loginMember(page);
  const work = page.getByRole("navigation", { name: "Hauptnavigation" });
  await work.getByRole("button", { name: "Finanzen" }).click();
  await work.getByRole("link", { name: "Konten und Kassen" }).click();
  await expect(page.getByText("Noch keine Konten angelegt.")).toBeVisible();
  await page.getByRole("button", { name: "Neues Konto" }).click();
  const acc = page.getByRole("dialog", { name: "Neues Konto" });
  await acc.getByLabel("Art").selectOption({ label: "Bankkonto" });
  await acc.getByLabel("Bezeichnung", { exact: true }).fill("Girokonto Test");
  await acc.getByLabel("IBAN").fill("DE00 1234");
  await acc.getByRole("button", { name: "Speichern" }).click();
  await expect(acc.getByText("Keine gültige IBAN (Prüfziffer)")).toBeVisible();
  await acc.getByLabel("Art").selectOption({ label: "Kasse" });
  await acc.getByLabel("Bezeichnung", { exact: true }).fill("Barkasse Test");
  await acc.getByLabel("Anfangssaldo in €").fill("50,00");
  await axe(page, "Neues Konto");
  await acc.getByRole("button", { name: "Speichern" }).click();
  await expect(acc).toBeHidden();
  const row = page.getByRole("row", { name: /Barkasse Test/ });
  await expect(row).toContainText("50,00");
  await axe(page, "Konten und Kassen");

  await row.getByRole("link", { name: "Kassenbuch" }).click();
  await expect(page.getByRole("heading", { name: "Kassenbuch: Barkasse Test" })).toBeVisible();
  const book = async (direction: string, amount: string, purpose: string) => {
    await page.getByRole("button", { name: "Buchung erfassen" }).click();
    const entry = page.getByRole("dialog", { name: "Buchung im Kassenbuch „Barkasse Test“" });
    await entry.getByLabel("Art").selectOption({ label: direction });
    await entry.getByLabel("Betrag in €").fill(amount);
    await entry.getByLabel("Verwendungszweck").fill(purpose);
    await entry.getByRole("button", { name: "Buchen" }).click();
    await expect(entry).toBeHidden();
  };
  await book("Einnahme", "40,00", "Beitrag bar, fiktiv");
  await book("Ausgabe", "12,50", "Briefmarken, fiktiv");
  await expect(page.getByText("Kontostand 77,50", { exact: false })).toBeVisible();
  await axe(page, "Kassenbuch");
  await page.getByRole("row", { name: /Briefmarken/ }).getByRole("button", { name: "Stornieren" }).click();
  const rev = page.getByRole("dialog", { name: "Buchung stornieren" });
  await rev.getByLabel("Grund").fill("Falscher Betrag, E2E-Test");
  await axe(page, "Buchung stornieren");
  await rev.getByRole("button", { name: "Stornieren" }).click();
  await expect(rev).toBeHidden();
  await expect(page.getByText("Kontostand 90,00", { exact: false })).toBeVisible();
  await expect(page.getByRole("row", { name: /Storno: Briefmarken/ })).toContainText("Falscher Betrag");

  await work.getByRole("link", { name: "Offene Posten" }).click();
  await expect(page.getByRole("heading", { name: "Offene Posten" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Altersstruktur der offenen Beträge" })).toBeVisible();
  await page.getByRole("button", { name: "Alle", exact: true }).click();
  await axe(page, "Offene Posten");
  expect(problems).toEqual([]);
});

test("Kontoauszug-Import: CSV hochladen, Spaltenzuordnung, Vorschau mit Vormerkung, Übernahme, Dublette (0.4.1, V-F-05)", async ({
  page,
}) => {
  const problems = watchProblems(page);
  const day = (offset: number) => new Date(Date.now() - offset * 86_400_000);
  const de = (d: Date) =>
    d.toLocaleDateString("de-DE", {
      day: "2-digit",
      month: "2-digit",
      year: "numeric",
    });
  const iso = (d: Date) => d.toLocaleDateString("sv-SE", { timeZone: "Europe/Berlin" });
  // Erfundener Auszug mit Beispiel-IBAN aus Bankdokumentationen; keine echten Kontodaten (V-X-04)
  const csv = [
    "Buchungstag;Betrag;Verwendungszweck;Beguenstigter/Zahlungspflichtiger;Info",
    `${de(day(3))};50,00;Mitgliedsbeitrag fiktiv;Erika Mustermann;Umsatz gebucht`,
    `${de(day(2))};-12,50;Kontofuehrung fiktiv;Beispielbank;Umsatz gebucht`,
    `${de(day(1))};20,00;Spende fiktiv;Max Beispiel;Umsatz vorgemerkt`,
  ].join("\r\n");

  await loginMember(page);
  const work = page.getByRole("navigation", { name: "Hauptnavigation" });
  await work.getByRole("button", { name: "Finanzen" }).click();
  await work.getByRole("link", { name: "Konten und Kassen" }).click();
  await page.getByRole("button", { name: "Neues Konto" }).click();
  const acc = page.getByRole("dialog", { name: "Neues Konto" });
  await acc.getByLabel("Art").selectOption({ label: "Bankkonto" });
  await acc.getByLabel("Bezeichnung", { exact: true }).fill("Girokonto Import");
  await acc.getByLabel("IBAN").fill("DE02 1203 0000 0000 2020 51");
  await acc.getByLabel("Anfangssaldo in €").fill("1.000,00");
  await acc.getByLabel("Anfangsdatum").fill(iso(day(30)));
  await acc.getByRole("button", { name: "Speichern" }).click();
  await expect(acc).toBeHidden();
  await page
    .getByRole("row", { name: /Girokonto Import/ })
    .getByRole("link", { name: "Buchungen" })
    .click();
  await expect(page.getByRole("heading", { name: "Buchungen: Girokonto Import" })).toBeVisible();
  await expect(page.getByText("Noch keine Kontoauszüge importiert.")).toBeVisible();

  const upload = async () => {
    await page.getByRole("button", { name: "Kontoauszug importieren" }).click();
    const dlg = page.getByRole("dialog", {
      name: "Kontoauszug importieren: Girokonto Import",
    });
    await dlg.getByLabel("Datei").setInputFiles({
      name: "umsaetze_fiktiv.csv",
      mimeType: "text/csv",
      buffer: Buffer.from(csv, "utf-8"),
    });
    await axe(page, "Kontoauszug hochladen");
    await dlg.getByRole("button", { name: "Hochladen und prüfen" }).click();
    await expect(page.getByRole("heading", { name: "Kontoauszug: umsaetze_fiktiv.csv" })).toBeVisible();
  };
  await upload();
  // Vorschlag der Zuordnung anhand der Spaltennamen; Vormerkung wird nicht übernommen
  await expect(page.getByRole("heading", { name: "Spaltenzuordnung (CSV)" })).toBeVisible();
  await expect(page.getByLabel("Buchungstag", { exact: true })).toHaveValue("Buchungstag");
  await expect(page.getByRole("row", { name: /Spende fiktiv/ })).toContainText("Vormerkung");
  await expect(page.getByText("nach Übernahme 1.037,50 €")).toBeVisible();
  await axe(page, "Kontoauszug Vorschau");
  await page.getByRole("button", { name: "Übernehmen" }).click();
  await page
    .getByRole("dialog", { name: "Bitte bestätigen" })
    .getByRole("button", { name: "Bestätigen" })
    .click();
  await expect(page.getByText(/Übernommen am .*: 2 Umsätze/)).toBeVisible();

  await page.getByRole("link", { name: "← Buchungen: Girokonto Import" }).click();
  await expect(page.getByText("Kontostand 1.037,50", { exact: false })).toBeVisible();
  await expect(page.getByRole("row", { name: /Mitgliedsbeitrag fiktiv/ })).toContainText("aus Kontoauszug");
  await expect(page.getByRole("row", { name: /umsaetze_fiktiv\.csv/ })).toContainText("2 übernommen");
  await axe(page, "Buchungen Bankkonto");

  // Dieselbe Datei noch einmal: als (vermutliche) Dubletten erkannt, Hinweis auf frühere Übernahme
  await upload();
  await expect(page.getByText(/bereits übernommen/)).toBeVisible();
  await expect(page.getByRole("row", { name: /Mitgliedsbeitrag fiktiv/ })).toContainText(
    "vermutliche Dublette",
  );
  await page.getByRole("button", { name: "Verwerfen" }).click();
  await page
    .getByRole("dialog", { name: "Bitte bestätigen" })
    .getByRole("button", { name: "Bestätigen" })
    .click();
  await expect(page.getByText("Der Probelauf wurde verworfen; gebucht wurde nichts.")).toBeVisible();
  expect(problems).toEqual([]);
});

test("SEPA-Lastschrift: Mandat erfassen, Einstellungen, Stapel vorbereiten (0.4.2, V-F-06, F-1, F-3, F-5)", async ({
  page,
}) => {
  const problems = watchProblems(page);
  const iso = (d: Date) => d.toLocaleDateString("sv-SE", { timeZone: "Europe/Berlin" });
  await loginMember(page);
  const work = page.getByRole("navigation", { name: "Hauptnavigation" });

  // Mandat zur importierten Bankverbindung (fiktiv); Referenz aus der Mitgliedsnummer (F-1)
  await work.getByRole("button", { name: "Mitglieder" }).click();
  await work.getByRole("link", { name: "Mitglieder und Kontakte" }).click();
  await page.getByRole("link", { name: "T100001", exact: true }).click();
  await page.getByRole("button", { name: "Bankverbindung", exact: true }).click();
  await expect(page.getByText("Kein Mandat erfasst.")).toBeVisible();
  await page.getByRole("button", { name: "Mandat erfassen" }).click();
  const dlg = page.getByRole("dialog", { name: "SEPA-Mandat erfassen" });
  await dlg.getByLabel("Datum der Unterschrift").fill(iso(new Date(Date.now() - 7 * 86_400_000)));
  await axe(page, "Mandat erfassen");
  await dlg.getByRole("button", { name: "Speichern" }).click();
  await expect(dlg).toBeHidden();
  const row = page.getByRole("row", { name: /T100001-01/ });
  await expect(row).toContainText("gültig");
  await expect(row).toContainText("wiederkehrend");
  await axe(page, "Reiter Bankverbindung mit Mandat");

  // Einstellungen: Vorabinformation 5 Tage (F-3), Vier-Augen für Lastschriften zunächst aus (F-5)
  await work.getByRole("button", { name: "Beiträge" }).click();
  await work.getByRole("link", { name: "Abrechnungseinstellungen" }).click();
  await expect(page.getByLabel("Frist der Vorabinformation (Tage)")).toHaveValue("5");
  await expect(page.getByLabel(/Vier-Augen-Prinzip bei Lastschriftstapeln/)).not.toBeChecked();

  // Lastschriften: Übersicht und Vorbereitung (ohne Rechnung mit Zahlungsart Lastschrift)
  await work.getByRole("button", { name: "Finanzen" }).click();
  await work.getByRole("link", { name: "Lastschriften" }).click();
  await expect(page.getByRole("heading", { name: "Lastschriften", level: 1 })).toBeVisible();
  await expect(page.getByText("Noch kein Lastschriftstapel.")).toBeVisible();
  await axe(page, "Lastschriften");
  await page.getByRole("button", { name: "Stapel vorbereiten" }).click();
  const batch = page.getByRole("dialog", { name: "Lastschriftstapel vorbereiten" });
  await expect(batch.getByText("Keine offene Rechnung mit Zahlungsart Lastschrift.")).toBeVisible();
  await expect(batch.getByRole("button", { name: /Stapel anlegen/ })).toBeDisabled();
  await axe(page, "Lastschriftstapel vorbereiten");
  await batch.getByRole("button", { name: "Abbrechen" }).click();
  expect(problems).toEqual([]);
});

test("Zuordnung und Umbuchung: Vorschlagsliste, Gegenbuchung in der Kasse, lösen (0.4.3, V-F-07, F-7)", async ({
  page,
}) => {
  const problems = watchProblems(page);
  await loginMember(page);
  const work = page.getByRole("navigation", { name: "Hauptnavigation" });

  // Zuordnung: der importierte Beitrag passt zu keiner Rechnung → kein Vorschlag (Betrag allein reicht nie)
  await work.getByRole("button", { name: "Finanzen" }).click();
  await work.getByRole("link", { name: "Zuordnung" }).click();
  await expect(page.getByRole("heading", { name: "Zuordnung", level: 1 })).toBeVisible();
  await expect(page.getByText("Keine Zahlungseingänge für diese Auswahl.")).toBeVisible();
  await page.getByLabel("Anzeigen").selectOption({ label: "ohne Vorschlag" });
  const payment = page.getByRole("row", { name: /Mitgliedsbeitrag fiktiv/ });
  await expect(payment).toContainText("kein Vorschlag");
  await expect(page.getByRole("button", { name: "Ausgewählte übernehmen (0)" })).toBeDisabled();
  await expect(page.getByRole("heading", { name: "Mögliche Umbuchungen zwischen Vereinskonten" })).toBeVisible();
  await axe(page, "Zuordnung");

  // Umsatz des Bankkontos als Einzahlung aus der Kasse verknüpfen: Gegenbuchung im Kassenbuch wird erzeugt.
  // Eigene Kasse mit Anfangsdatum vor dem Umsatz (Buchungen frühestens am Anfangsdatum)
  await work.getByRole("link", { name: "Konten und Kassen" }).click();
  await page.getByRole("button", { name: "Neues Konto" }).click();
  const acc = page.getByRole("dialog", { name: "Neues Konto" });
  await acc.getByLabel("Art").selectOption({ label: "Kasse" });
  await acc.getByLabel("Bezeichnung", { exact: true }).fill("Wechselgeldkasse");
  await acc.getByLabel("Anfangsdatum").fill(
    new Date(Date.now() - 30 * 86_400_000).toLocaleDateString("sv-SE", { timeZone: "Europe/Berlin" }),
  );
  await acc.getByRole("button", { name: "Speichern" }).click();
  await expect(acc).toBeHidden();
  await page
    .getByRole("row", { name: /Girokonto Import/ })
    .getByRole("link", { name: "Buchungen" })
    .click();
  const row = page.getByRole("row", { name: /Mitgliedsbeitrag fiktiv/ });
  await row.getByRole("button", { name: "Als Umbuchung" }).click();
  const dlg = page.getByRole("dialog", { name: "Als Umbuchung verknüpfen" });
  await dlg.getByLabel(/Gegenbuchung im Kassenbuch erzeugen/).check();
  await dlg.getByLabel("Kasse", { exact: true }).selectOption({ label: "Wechselgeldkasse" });
  await dlg.getByLabel("Notiz (optional)").fill("Einzahlung fiktiv");
  await axe(page, "Als Umbuchung verknüpfen");
  await dlg.getByRole("button", { name: "Verknüpfen" }).click();
  await expect(dlg).toBeHidden();
  await expect(row).toContainText("Umbuchung von Wechselgeldkasse");
  await expect(page.getByRole("row", { name: /Umbuchungen \(nicht in der Summe\)/ })).toContainText("50,00");
  await axe(page, "Buchungen mit Umbuchung");

  // Lösen mit Grund: danach wieder ein offener Zahlungseingang
  await row.getByRole("button", { name: "Umbuchung lösen" }).click();
  const rel = page.getByRole("dialog", { name: "Umbuchung lösen" });
  await rel.getByLabel("Grund").fill("Test: falsch verknüpft");
  await rel.getByRole("button", { name: "Lösen" }).click();
  await expect(rel).toBeHidden();
  await expect(row).not.toContainText("Umbuchung von");
  await expect(row).toContainText("nicht zugeordnet");
  expect(problems).toEqual([]);
});

test("Bankzugang (Simulation): einrichten, synchronisieren mit TAN, Umsätze abrufen, Probelauf (0.4.4, V-F-04, V-F-08)", async ({
  page,
}) => {
  const problems = watchProblems(page);
  await loginMember(page);
  const work = page.getByRole("navigation", { name: "Hauptnavigation" });

  // Das Vereinskonto „Girokonto Import“ (Kontoauszug-Test) hat die Beispiel-IBAN des Simulationsadapters und
  // wird beim Synchronisieren automatisch verknüpft; keine echte Bankverbindung
  await work.getByRole("button", { name: "Finanzen" }).click();
  await work.getByRole("link", { name: "Bankzugänge" }).click();
  await expect(page.getByRole("heading", { name: "Bankzugänge", level: 1 })).toBeVisible();
  await expect(page.getByText(/verbindet sich mit keiner Bank/)).toBeVisible();
  await page.getByRole("button", { name: "Bankzugang einrichten" }).click();
  const create = page.getByRole("dialog", { name: "Bankzugang einrichten" });
  await create.getByLabel("Bezeichnung").fill("Übungszugang");
  await create.getByLabel("Anmeldename bei der Bank").fill("uebung.fiktiv");
  await axe(page, "Bankzugang einrichten");
  await create.getByRole("button", { name: "Einrichten" }).click();
  await expect(create).toBeHidden();
  const card = page.getByRole("region", { name: /^Übungszugang/ });
  await expect(card).toContainText("noch nicht synchronisiert");

  // Synchronisieren: PIN, dann TAN der Simulation; PIN wird für die Freigabe erneut abgefragt
  await card.getByRole("button", { name: "Synchronisieren" }).click();
  const flow = page.getByRole("dialog", { name: /Synchronisieren/ });
  await flow.getByLabel("PIN").fill("Fiktiv-1234");
  await flow.getByRole("button", { name: "Weiter" }).click();
  await expect(flow.getByText(/Bitte geben Sie die TAN 123456 ein/)).toBeVisible();
  await expect(flow.getByLabel("PIN")).toHaveValue("");
  await flow.getByLabel("PIN").fill("Fiktiv-1234");
  await flow.getByLabel("TAN").fill("123456");
  await axe(page, "Freigabe mit TAN");
  await flow.getByRole("button", { name: "TAN senden" }).click();
  await expect(flow.getByText("Abgeschlossen.")).toBeVisible();
  await flow.getByRole("button", { name: "Schließen" }).click();
  await expect(card).toContainText("synchronisiert");
  await expect(card.getByRole("link", { name: "Girokonto Import" })).toBeVisible();
  await axe(page, "Bankzugänge");

  // Umsätze der letzten 30 Tage: ohne TAN, Ergebnis ist ein Kontoauszug im Probelauf
  await card.getByRole("button", { name: "Umsätze abrufen" }).click();
  const fetch = page.getByRole("dialog", { name: "Umsätze abrufen" });
  await fetch.getByLabel("PIN").fill("Fiktiv-1234");
  await fetch.getByRole("button", { name: "Weiter" }).click();
  await expect(page.getByRole("heading", { name: /Kontoauszug: Simulation_2051/, level: 1 })).toBeVisible();
  await expect(page.getByText(/Diese Umsätze sind erfunden/)).toBeVisible();
  await expect(page.getByText(/von der Bank abgerufen/)).toBeVisible();
  await axe(page, "Kontoauszug aus Simulation");
  expect(problems).toEqual([]);
});

test("Buchungen: Vorschlagsliste, Projekt, Aufteilung 50/40/30 mit Restanzeige (0.5.0, AT-07, V-K-02, V-K-03)", async ({
  page,
}) => {
  const problems = watchProblems(page);
  // Rolle „Buchhaltung“ entsteht beim Update automatisch, wird aber nicht automatisch vergeben
  await loginWithCode(page);
  await page.goto("/app/admin/benutzer");
  await page.getByRole("link", { name: /Mitgliedertest/ }).click();
  await page.getByRole("button", { name: "Rolle zuweisen" }).click();
  const assign = page.getByRole("dialog", { name: "Rolle zuweisen" });
  await assign.getByLabel("Rolle").selectOption({ label: "Buchhaltung" });
  await assign.getByLabel("Begründung").fill("E2E-Test Buchhaltung, fiktive Daten");
  await assign.getByRole("button", { name: "Zuweisen" }).click();
  await expect(page.getByRole("cell", { name: "Buchhaltung", exact: true })).toBeVisible();
  await page.context().clearCookies();

  await loginMember(page);
  const work = page.getByRole("navigation", { name: "Hauptnavigation" });
  await work.getByRole("button", { name: "Finanzen" }).click();
  await work.getByRole("link", { name: "Klassifikation" }).click();
  await expect(page.getByRole("heading", { name: "Klassifikation", level: 1 })).toBeVisible();
  await page.getByRole("button", { name: "Vorschlagsliste einspielen" }).click();
  await page.getByRole("dialog", { name: "Bitte bestätigen" }).getByRole("button", { name: "Bestätigen" }).click();
  const tel = page.getByRole("row", { name: /^A10\.03 Telefon\/Internet/ });
  await expect(tel).toContainText("ideeller Bereich");

  await page.getByRole("button", { name: "Projekt anlegen" }).click();
  const prj = page.getByRole("dialog", { name: "Projekt anlegen" });
  await prj.getByLabel("Code").fill("PA");
  await prj.getByLabel("Bezeichnung").fill("Projekt A");
  await prj.getByRole("button", { name: "Speichern" }).click();
  await expect(prj).toBeHidden();
  await tel.getByRole("button", { name: "Verwendung anlegen in Telefon/Internet" }).click();
  const pur = page.getByRole("dialog", { name: "Verwendung anlegen" });
  await pur.getByLabel("Code").fill("PA");
  await pur.getByLabel("Bezeichnung").fill("Projekt A");
  await pur.getByLabel("Projekt (optional)").selectOption({ label: "PA Projekt A" });
  await axe(page, "Verwendung anlegen");
  await pur.getByRole("button", { name: "Speichern" }).click();
  await expect(pur).toBeHidden();
  await expect(page.getByRole("row", { name: /^PA Projekt A · Projekt Projekt A/ })).toBeVisible();
  await axe(page, "Klassifikation");

  // Ausgabe in der Kasse, die auf drei Verwendungen aufgeteilt wird
  await work.getByRole("link", { name: "Konten und Kassen" }).click();
  await page.getByRole("row", { name: /Barkasse Test/ }).getByRole("link", { name: "Kassenbuch" }).click();
  await page.getByRole("button", { name: "Buchung erfassen" }).click();
  const entry = page.getByRole("dialog", { name: "Buchung im Kassenbuch „Barkasse Test“" });
  await entry.getByLabel("Art").selectOption({ label: "Ausgabe" });
  await entry.getByLabel("Betrag in €").fill("120,00");
  await entry.getByLabel("Verwendungszweck").fill("Telefon Dezember, fiktiv");
  await entry.getByRole("button", { name: "Buchen" }).click();
  await expect(entry).toBeHidden();

  await work.getByRole("link", { name: "Buchungen" }).click();
  await expect(page.getByRole("heading", { name: "Buchungen", level: 1 })).toBeVisible();
  await page.getByLabel("Suche").fill("Telefon Dezember");
  const row = page.getByRole("row", { name: /Telefon Dezember, fiktiv/ });
  await expect(row).toContainText("offen");
  await axe(page, "Buchungen");
  await row.getByRole("button", { name: "Zuordnen" }).click();
  const dlg = page.getByRole("dialog", { name: "Buchung zuordnen" });
  const fill = async (n: number, amount: string, purpose: string) => {
    await dlg.getByRole("button", { name: "Teilposition hinzufügen" }).click();
    const g = dlg.getByRole("group", { name: `Teilposition ${n}` });
    await g.getByLabel("Betrag in €").fill(amount);
    await g.getByLabel("Kategorie").selectOption({ label: "A10 Verwaltung" });
    await g.getByLabel("Kosten-/Erlösart").selectOption({ label: "A10.03 Telefon/Internet" });
    await g.getByLabel("Verwendung").selectOption({ label: purpose });
  };
  await fill(1, "50,00", "Allgemein");
  await fill(2, "40,00", "Projekt A");
  await expect(dlg.getByRole("group", { name: "Teilposition 2" }).getByLabel("Projekt (optional)")).toHaveValue(/.+/);
  await fill(3, "29,99", "Allgemein");
  await expect(dlg.getByText("Noch nicht zugeordnet: 0,01 €")).toBeVisible();
  await dlg.getByRole("group", { name: "Teilposition 3" }).getByLabel("Betrag in €").fill("30,00");
  await expect(dlg.getByText("Vollständig zugeordnet.")).toBeVisible();
  await axe(page, "Buchung zuordnen");
  await dlg.getByRole("button", { name: "Speichern" }).click();
  await expect(dlg).toBeHidden();
  await page.getByLabel("Status", { exact: true }).selectOption("complete");
  await expect(page.getByRole("row", { name: /Telefon Dezember, fiktiv/ })).toContainText("vollständig zugeordnet");
  expect(problems).toEqual([]);
});

test("Festschreiben, Korrektur und Jahresabschluss (0.5.1, V-K-04, P-5 bis P-7)", async ({ page }) => {
  const problems = watchProblems(page);
  await loginMember(page);
  const work = page.getByRole("navigation", { name: "Hauptnavigation" });
  await work.getByRole("button", { name: "Finanzen" }).click();
  await work.getByRole("link", { name: "Buchungen" }).click();
  await page.getByLabel("Status", { exact: true }).selectOption("complete");
  await page.getByLabel("Suche").fill("Telefon Dezember");
  const row = page.getByRole("row", { name: /Telefon Dezember, fiktiv/ });
  await row.getByRole("checkbox").check();
  await page.getByRole("button", { name: "Ausgewählte festschreiben (1)" }).click();
  await expect(page.getByText(/1 Buchung festgeschrieben \(Belege \d{4}-KASSE-0001\)/)).toBeVisible();
  await page.getByLabel("Status", { exact: true }).selectOption("finalized");
  const done = page.getByRole("row", { name: /Telefon Dezember, fiktiv/ });
  await expect(done).toContainText("festgeschrieben");
  await expect(done).toContainText(/\d{4}-KASSE-0001/);
  await axe(page, "Buchungen festgeschrieben");

  // Korrektur: neue Buchung, alte bleibt im Verlauf
  await done.getByRole("button", { name: "Ansehen" }).click();
  const dlg = page.getByRole("dialog", { name: /^Buchung \d{4}-KASSE-0001$/ });
  await expect(dlg.getByText("Die Buchung ist festgeschrieben und unveränderlich.", { exact: false })).toBeVisible();
  await dlg.getByRole("button", { name: "Korrigieren" }).click();
  await dlg.getByLabel("Grund der Korrektur").fill("E2E: Aufteilung ändern, fiktiv");
  await axe(page, "Korrektur");
  await dlg.getByRole("button", { name: "Korrektur anlegen" }).click();
  const edit = page.getByRole("dialog", { name: "Buchung zuordnen" });
  await expect(edit.getByText("Verlauf: 1 ersetzte Buchung")).toBeVisible();
  await edit.getByRole("button", { name: "Festschreiben" }).click();
  await expect(page.getByRole("dialog", { name: /^Buchung \d{4}-KASSE-0002$/ })).toBeVisible();
  await page.keyboard.press("Escape");

  // Jahresabschluss eines vergangenen, leeren Geschäftsjahres
  await work.getByRole("link", { name: "Periodenabschluss" }).click();
  await expect(page.getByRole("heading", { name: "Periodenabschluss", level: 1 })).toBeVisible();
  await page.getByLabel("Geschäftsjahr").fill("2025");
  await page.getByRole("button", { name: "Geschäftsjahr übernehmen" }).click();
  await page.getByRole("button", { name: "Prüfen" }).click();
  await expect(page.getByText("Alle Umsätze im Zeitraum sind festgeschrieben oder neutral.")).toBeVisible();
  await page.getByRole("checkbox", { name: /Salden mit Kontoauszügen und Kassenzählung abgeglichen/ }).check();
  await axe(page, "Periodenabschluss");
  await page.getByRole("button", { name: "Geschäftsjahr abschließen" }).click();
  const locked = page.getByRole("row", { name: /01\.01\.2025 – 31\.12\.2025/ });
  await expect(locked).toContainText("Jahresabschluss");
  await expect(locked).toContainText("gesperrt");
  // Wiederöffnen ist nicht Teil der Rolle „Buchhaltung“
  await expect(locked.getByRole("button", { name: "Wieder öffnen" })).toHaveCount(0);
  expect(problems).toEqual([]);
});

test("Belege: hochladen, Angaben ergänzen, mit Umsatz verknüpfen, Belegstatus (0.5.2, V-D-01, V-D-02)", async ({
  page,
}) => {
  const problems = watchProblems(page);
  await loginMember(page);
  const work = page.getByRole("navigation", { name: "Hauptnavigation" });
  await work.getByRole("button", { name: "Finanzen" }).click();
  await work.getByRole("link", { name: "Belege" }).click();
  await expect(page.getByRole("heading", { name: "Belege", level: 1 })).toBeVisible();
  await expect(page.getByText("Der Belegeingang ist leer.")).toBeVisible();
  await axe(page, "Belege leer");

  // Fiktive Quittung (1×1-PNG)
  const png = Buffer.from(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==",
    "base64",
  );
  await page.getByLabel("Dateien auswählen oder hierher ziehen").setInputFiles({
    name: "quittung-fiktiv.png",
    mimeType: "image/png",
    buffer: png,
  });
  await expect(page.getByText("quittung-fiktiv.png: abgelegt")).toBeVisible();
  await expect(page.getByRole("row", { name: /quittung-fiktiv\.png/ })).toContainText("offen");
  await page.getByRole("button", { name: "Angaben ergänzen" }).click();
  const dlg = page.getByRole("dialog", { name: /^Sonstiges/ });
  await dlg.getByLabel("Belegart").selectOption("invoice");
  await dlg.getByLabel("Nummer").fill("Q-2027-01");
  await dlg.getByLabel("Aussteller").fill("Muster Bürobedarf, fiktiv");
  await dlg.getByRole("button", { name: "Angaben speichern" }).click();
  const doc = page.getByRole("dialog", { name: "Rechnung Q-2027-01" });
  await expect(doc).toBeVisible();
  await doc.getByLabel("Umsatz suchen").fill("Telefon Dezember");
  await doc.getByRole("button", { name: /^Mit Umsatz vom .* verknüpfen$/ }).first().click();
  await expect(doc.getByText(/Telefon Dezember, fiktiv/).first()).toBeVisible();
  await axe(page, "Beleg verknüpft");
  await page.keyboard.press("Escape");

  // Belegstatus in den Buchungen
  await work.getByRole("link", { name: "Buchungen" }).click();
  await page.getByLabel("Status", { exact: true }).selectOption("");
  await page.getByLabel("Belegstatus").selectOption("present");
  const row = page.getByRole("row", { name: /Telefon Dezember, fiktiv/ }).first();
  await expect(row).toContainText("vorhanden");
  await row.getByRole("button", { name: "Ansehen" }).click();
  const booking = page.getByRole("dialog", { name: /^Buchung / });
  await expect(booking.getByRole("link", { name: "Rechnung Q-2027-01" })).toBeVisible();
  await axe(page, "Buchung mit Beleg");
  expect(problems).toEqual([]);
});

test("Auswertungen: Summen, Teilpositionen, Umsatzübersicht, Kassenbericht (0.5.3, V-A-01, V-D-02, V-K-05)", async ({
  page,
}) => {
  const problems = watchProblems(page);
  await loginMember(page);
  const work = page.getByRole("navigation", { name: "Hauptnavigation" });
  await work.getByRole("button", { name: "Finanzen" }).click();
  await work.getByRole("link", { name: "Auswertungen" }).click();
  await expect(page.getByRole("heading", { name: "Auswertungen", level: 1 })).toBeVisible();

  // Auswertung: Kategorie A10 enthält die aufgeteilte Telefonrechnung, aufklappbar bis zur Teilposition
  const cat = page.getByRole("button", { name: "A10 Verwaltung", exact: true });
  await expect(cat).toBeVisible();
  await expect(page.getByRole("row", { name: /Summe zugeordnet/ })).toBeVisible();
  await cat.click();
  await expect(page.getByRole("row", { name: /A10\.03 Telefon\/Internet/ }).first()).toContainText("120,00");
  await page.getByRole("button", { name: /Teilpositionen zu A10\.03 Telefon\/Internet anzeigen/ }).click();
  await expect(page.getByRole("heading", { name: /Teilpositionen: A10\.03/ })).toBeVisible();
  await expect(page.getByRole("row", { name: /Telefon Dezember, fiktiv/ }).first()).toBeVisible();
  await axe(page, "Auswertung mit Teilpositionen");
  const pdf = page.waitForEvent("download");
  await page.getByRole("button", { name: "PDF herunterladen" }).click();
  expect((await pdf).suggestedFilename()).toMatch(/\.pdf$/);

  // Interne Umsatzübersicht: deutlich als kein Bank-Original gekennzeichnet
  await page.getByRole("button", { name: "Umsatzübersicht" }).click();
  await page.getByLabel("Konto").selectOption({ label: "Barkasse Test" });
  await expect(page.getByText("Interne Umsatzübersicht – kein Bank-Original")).toBeVisible();
  await expect(page.getByRole("row", { name: /Anfangssaldo/ })).toBeVisible();
  await axe(page, "Umsatzübersicht");

  // Kassenbericht mit Belegnummern als PDF
  await page.getByRole("button", { name: "Kassenbericht" }).click();
  await expect(page.getByRole("row", { name: /Endsaldo/ })).toBeVisible();
  const cash = page.waitForEvent("download");
  await page.getByRole("button", { name: "PDF herunterladen" }).click();
  expect((await cash).suggestedFilename()).toMatch(/\.pdf$/);
  await axe(page, "Kassenbericht");

  // Fehlende Belege und Kassenprüfung
  await page.getByRole("button", { name: "Fehlende Belege" }).click();
  await expect(page.getByRole("heading", { name: /Umsätze ohne Beleg/ })).toBeVisible();
  await page.getByRole("button", { name: "Kassenprüfung" }).click();
  await expect(page.getByRole("heading", { name: "Export für die Kassenprüfung" })).toBeVisible();
  await expect(page.getByText(/Das Geschäftsjahr \d{4} ist/)).toBeVisible();
  await axe(page, "Kassenprüfung");
  expect(problems).toEqual([]);
});

test("Mitgliederstatistik und Beitrags-Soll/Ist: Vorjahresvergleich, Excel-Export (0.7.0, V-A-02)", async ({
  page,
}) => {
  const problems = watchProblems(page);
  await loginMember(page);
  const work = page.getByRole("navigation", { name: "Hauptnavigation" });
  await work.getByRole("button", { name: "Mitglieder" }).click();
  await work.getByRole("link", { name: "Statistik" }).click();
  await expect(page.getByRole("heading", { name: "Mitgliederstatistik", level: 1 })).toBeVisible();
  await expect(page.getByRole("row", { name: /Aktive Mitglieder am/ })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Nach Altersgruppe" })).toBeVisible();
  await page.getByLabel("Mit dem Vorjahr vergleichen").check();
  await expect(page.getByRole("columnheader", { name: "Vorjahr" }).first()).toBeVisible();
  await axe(page, "Mitgliederstatistik");
  const xlsx = page.waitForEvent("download");
  await page.getByRole("button", { name: "Excel herunterladen" }).click();
  expect((await xlsx).suggestedFilename()).toMatch(/^Mitgliederstatistik_.*\.xlsx$/);

  await work.getByRole("button", { name: "Finanzen" }).click();
  await work.getByRole("link", { name: "Beitrags-Soll/Ist" }).click();
  await expect(page.getByRole("heading", { name: "Beitrags-Soll/Ist", level: 1 })).toBeVisible();
  await expect(page.getByRole("row", { name: /^Summe/ })).toBeVisible();
  await page.getByLabel("Mit dem Vorjahr vergleichen").check();
  await expect(page.getByRole("columnheader", { name: "Vorjahr Soll" })).toBeVisible();
  await axe(page, "Beitrags-Soll/Ist");
  const csv = page.waitForEvent("download");
  await page.getByRole("button", { name: "CSV herunterladen" }).click();
  expect((await csv).suggestedFilename()).toMatch(/^Beitrags-Soll-Ist_.*\.csv$/);

  // Auswertungen der Buchhaltung bieten Excel zusätzlich zu PDF und CSV
  await work.getByRole("link", { name: "Auswertungen" }).click();
  const ev = page.waitForEvent("download");
  await page.getByRole("button", { name: "Excel herunterladen" }).click();
  expect((await ev).suggestedFilename()).toMatch(/\.xlsx$/);
  expect(problems).toEqual([]);
});

test("Mahnwesen: Vorschläge, Einstellungen mit Platzhalterprüfung, Nummernkreis MA (0.7.1, V-B-07, C-1 bis C-8)", async ({
  page,
}) => {
  const problems = watchProblems(page);
  await loginMember(page);
  const work = page.getByRole("navigation", { name: "Hauptnavigation" });
  await work.getByRole("button", { name: "Beiträge" }).click();
  await work.getByRole("link", { name: "Mahnungen" }).click();
  await expect(page.getByRole("heading", { name: "Mahnungen", level: 1 })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Vorschläge" })).toBeVisible();
  await expect(page.getByText("Gemahnt wird erst ab einem offenen Betrag von 1,00", { exact: false })).toBeVisible();
  await axe(page, "Mahnungen Vorschläge");
  const tabs = page.getByRole("navigation", { name: "Bereiche" });
  await tabs.getByRole("button", { name: /^Entwürfe/ }).click();
  await expect(page.getByText("Keine Entwürfe.")).toBeVisible();
  await axe(page, "Mahnungen Entwürfe");

  await tabs.getByRole("button", { name: "Einstellungen", exact: true }).click();
  const form = page.getByRole("form", { name: "Einstellungen Mahnwesen" });
  await expect(form.getByLabel("Zahlungserinnerung: Tage nach Fälligkeit")).toHaveValue("14");
  const body = form.getByLabel("Text Zahlungserinnerung");
  const original = await body.inputValue();
  await body.fill(`${original}\nIBAN: {iban}`);
  await expect(form.getByText("Unbekannt: {iban}")).toBeVisible();
  await form.getByRole("button", { name: "Speichern" }).click();
  await expect(form.getByText("Unbekannter Platzhalter {iban}", { exact: false })).toBeVisible();
  await body.fill(original);
  await form.getByLabel("Zahlungserinnerung: Tage nach Fälligkeit").fill("21");
  await form.getByRole("button", { name: "Vorschau mit Beispielwerten" }).first().click();
  await expect(form.getByText("Erika Beispiel", { exact: false }).first()).toBeVisible();
  await form.getByRole("button", { name: "Speichern" }).click();
  await expect(form.getByText("Gespeichert.")).toBeVisible();
  await axe(page, "Mahnungen Einstellungen");
  await page.reload();
  await tabs.getByRole("button", { name: "Einstellungen", exact: true }).click();
  await expect(page.getByLabel("Zahlungserinnerung: Tage nach Fälligkeit")).toHaveValue("21");
  await page.context().clearCookies();

  // Eigener Nummernkreis für Mahnungen unter Vereinseinstellungen
  const year = new Date().toLocaleDateString("sv-SE", { timeZone: "Europe/Berlin" }).slice(0, 4);
  await loginWithCode(page);
  await page.goto("/app/admin/verein");
  await expect(page.getByText(`MA-${year}-00001`)).toBeVisible();
  expect(problems).toEqual([]);
});

test("Zuwendungsbestätigungen: Sperre ohne Bescheid, Spende erfassen, Einstellungen, Nummernkreis ZB (0.7.3, V-S-01, E-1 bis E-8)", async ({
  page,
}) => {
  const problems = watchProblems(page);
  await loginMember(page);
  const work = page.getByRole("navigation", { name: "Hauptnavigation" });
  await work.getByRole("button", { name: "Beiträge" }).click();
  await work.getByRole("link", { name: "Zuwendungsbestätigungen" }).click();
  await expect(page.getByRole("heading", { name: "Zuwendungsbestätigungen", level: 1 })).toBeVisible();
  // ohne Angaben zur Steuerbegünstigung keine Freigabe (E-6)
  await expect(page.getByText("Zuwendungsbestätigungen können derzeit nicht freigegeben werden")).toBeVisible();
  await expect(page.getByText("Mitgliedsbeiträge sind nicht abziehbar; bestätigt werden nur Spenden.")).toBeVisible();
  await expect(page.getByRole("heading", { name: /^Zuwendungen \d{4}$/ })).toBeVisible();
  await axe(page, "Zuwendungen");

  await page.getByRole("button", { name: "Spende erfassen" }).click();
  const add = page.getByRole("dialog", { name: "Spende erfassen" });
  await expect(add.getByRole("heading", { name: "1. Zahlungseingang" })).toBeVisible();
  await expect(add.getByRole("button", { name: "Spende erfassen" })).toBeDisabled();
  await axe(page, "Spende erfassen");
  await add.getByRole("button", { name: "Abbrechen" }).click();

  const tabs = page.getByRole("navigation", { name: "Bereiche" });
  await tabs.getByRole("button", { name: "Sammelbestätigungen" }).click();
  await expect(page.getByLabel("Kalenderjahr")).toBeVisible();
  await axe(page, "Sammelbestätigungen");
  await tabs.getByRole("button", { name: /^Entwürfe/ }).click();
  await expect(page.getByText("Keine Entwürfe.")).toBeVisible();

  // maschinell erstellt nur nach Anzeige beim Finanzamt (E-5)
  await tabs.getByRole("button", { name: "Einstellungen", exact: true }).click();
  const form = page.getByRole("form", { name: "Einstellungen Zuwendungsbestätigungen" });
  await form.getByLabel("Unterschrift").selectOption("machine");
  await form.getByRole("button", { name: "Speichern" }).click();
  await expect(form.getByText("dem Finanzamt angezeigt ist", { exact: false }).first()).toBeVisible();
  await form.getByLabel("Unterschrift").selectOption("signature");
  await form.getByLabel("Name der unterschreibenden Person").fill("Karla Kasse");
  await form.getByLabel("Funktion").fill("Schatzmeisterin");
  await form.getByRole("button", { name: "Speichern" }).click();
  await expect(form.getByText("Gespeichert.")).toBeVisible();
  await axe(page, "Zuwendungsbestätigungen Einstellungen");
  await page.context().clearCookies();

  // Angaben zur Steuerbegünstigung unter sys → Organisation, Nummernkreis ZB unter Verein
  const year = new Date().toLocaleDateString("sv-SE", { timeZone: "Europe/Berlin" }).slice(0, 4);
  await loginWithCode(page);
  await page.goto("/app/admin/organisation");
  await expect(page.getByLabel("Art des Bescheids")).toBeVisible();
  await expect(page.getByLabel("Steuerbegünstigte Zwecke")).toBeVisible();
  await page.goto("/app/admin/verein");
  await expect(page.getByText(`ZB-${year}-00001`)).toBeVisible();
  expect(problems).toEqual([]);
});

test("Übersicht: Kennzahlen je Recht, Sprung in die gefilterte Liste (0.7.2, V-UI-03)", async ({ page }) => {
  const problems = watchProblems(page);
  await loginMember(page);
  await expect(page.getByRole("heading", { name: /^Übersicht zum/, level: 2 })).toBeVisible();
  const members = page.getByRole("region", { name: "Aktive Mitglieder" });
  await expect(members).toBeVisible();
  await expect(page.getByRole("region", { name: "Offene Forderungen" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Anstehende Ein- und Austritte" })).toBeVisible();
  await axe(page, "Übersicht");
  // Aktive Mitglieder → Mitgliederliste mit Statusfilter
  await members.getByRole("link", { name: /aktiv/ }).click();
  await expect(page).toHaveURL(/:\d+\/app\/mitglieder\?status=active$/);
  await expect(page.getByRole("heading", { name: "Mitglieder und Kontakte", level: 1 })).toBeVisible();
  // Überfällige Rechnungen → offene Posten mit vorgewähltem Reiter
  await page.goto("/app/");
  await page
    .getByRole("region", { name: "Offene Forderungen" })
    .getByRole("link", { name: /davon überfällig/ })
    .click();
  await expect(page).toHaveURL(/:\d+\/app\/finanzen\/offene-posten\?state=overdue$/);
  await expect(
    page.getByRole("navigation", { name: "Zahlungsstand" }).getByRole("button", { name: "Überfällig" }),
  ).toHaveAttribute("aria-current", "page");
  // Anstehende Austritte → Mitgliederliste mit Austrittsfilter in den Feldern
  await page.goto("/app/");
  await page
    .getByRole("region", { name: "Anstehende Ein- und Austritte" })
    .getByRole("link", { name: /Austritte/ })
    .click();
  await expect(page).toHaveURL(/:\d+\/app\/mitglieder\?exit_from=\d{4}-\d{2}-\d{2}&exit_to=/);
  await expect(page.getByLabel("Austritt ab")).not.toHaveValue("");
  expect(problems).toEqual([]);
});

test("Förderprojekte: Förderangaben, Teilbetrag aus aufgeteilter Buchung, Nachweispaket (0.5.4, V-D-03, V-D-04, AT-10)", async ({
  page,
}) => {
  const problems = watchProblems(page);
  await loginMember(page);
  const work = page.getByRole("navigation", { name: "Hauptnavigation" });
  await work.getByRole("button", { name: "Finanzen" }).click();

  // Projekt A aus 0.5.0 als Förderprojekt kennzeichnen
  await work.getByRole("link", { name: "Klassifikation" }).click();
  const projects = page.getByRole("region", { name: "Projekte" });
  await projects.getByRole("row", { name: /Projekt A/ }).getByRole("button", { name: "Bearbeiten" }).click();
  const dlg = page.getByRole("dialog", { name: /Projekt „Projekt A“ bearbeiten/ });
  await dlg.getByLabel(/Förderprojekt/).check();
  await dlg.getByRole("button", { name: "Speichern" }).click();
  await expect(projects.getByRole("row", { name: /Projekt A/ })).toContainText("Förderprojekt");

  // Förderprojekte: Pflichtangaben, dann Übersicht mit dem Projektanteil der aufgeteilten Telefonrechnung
  await work.getByRole("link", { name: "Förderprojekte" }).click();
  await expect(page.getByRole("heading", { name: "Förderprojekte", level: 1 })).toBeVisible();
  await page.getByRole("button", { name: "PA Projekt A" }).click();
  await page.getByRole("button", { name: "Förderangaben speichern" }).click();
  await expect(page.getByText("Bitte den Fördergeber angeben")).toBeVisible();
  await page.getByLabel("Fördergeber").fill("Stiftung Muster, fiktiv");
  await page.getByLabel("Bewilligtes Budget (€)").fill("500,00");
  await page.getByLabel(/A10\.03 Telefon\/Internet \(alle Verwendungen\)/).check();
  await page.getByRole("button", { name: "Förderangaben speichern" }).click();
  await expect(page.getByRole("table", { name: "Förderprojekte" }).getByRole("row", { name: /PA Projekt A/ })).toContainText(
    "Stiftung Muster, fiktiv",
  );

  await page.getByLabel("Von", { exact: true }).fill("2026-01-01");
  const row = page.getByRole("row", { name: /Telefon Dezember, fiktiv/ });
  await expect(row).toContainText("40,00");
  await expect(row).toContainText("von -120,00");
  await expect(row).toContainText("Kassenbuch");
  await axe(page, "Förderprojekt mit Übersicht");

  // Nachweispaket als ZIP
  const zip = page.waitForEvent("download");
  await page.getByRole("button", { name: "Nachweispaket (ZIP) herunterladen" }).click();
  expect((await zip).suggestedFilename()).toMatch(/^Nachweis_PA_.*\.zip$/);
  expect(problems).toEqual([]);
});

test("Löschliste: Vorschlag, Freigabe durch zweite Person, Anonymisierung, Auskunft als PDF (0.5.5, OE-15)", async ({
  page,
}) => {
  const problems = watchProblems(page);
  test.setTimeout(120_000); // ggf. Warten auf ein neues TOTP-Zeitfenster
  const DS_USER = "ds.e2e";
  const DS_START = "Start-Passwort-Datenschutz-2026";
  const DS_PW = "Datenschutz-Passwort-E2E-2026";
  // Die Administration legt eine Rolle mit den Datenschutzrechten an und weist sie zwei Personen zu (Vier-Augen)
  await loginWithCode(page);
  await page.goto("/app/admin/rollen");
  await page.getByRole("button", { name: "Neue Rolle" }).click();
  await page.getByLabel("Name").fill("Datenschutz E2E");
  await page.getByRole("checkbox", { name: /privacy\.deletions/ }).check();
  await page.getByRole("checkbox", { name: /privacy\.disclosure/ }).check();
  await page.getByRole("button", { name: "Speichern", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Datenschutz E2E", level: 2 })).toBeVisible();
  await expect(page.getByRole("link", { name: "Löschliste" })).toHaveCount(0); // Administration erhält das Recht nicht
  await page.goto("/app/admin/benutzer");
  await page.getByRole("link", { name: /Mitgliedertest/ }).click();
  await page.getByRole("button", { name: "Rolle zuweisen" }).click();
  const dialog = page.getByRole("dialog", { name: "Rolle zuweisen" });
  await dialog.getByLabel("Rolle").selectOption({ label: "Datenschutz E2E" });
  await dialog.getByLabel("Begründung").fill("E2E-Test Löschliste, fiktive Daten");
  await dialog.getByRole("button", { name: "Zuweisen" }).click();
  await expect(page.getByRole("cell", { name: "Datenschutz E2E" })).toBeVisible();
  await page.goto("/app/admin/benutzer");
  await page.getByRole("button", { name: "Lokales Konto anlegen" }).click();
  await page.getByLabel("Benutzername").fill(DS_USER);
  await page.getByLabel("Vorname").fill("Dana");
  await page.getByLabel("Nachname").fill("Datenschutztest");
  await page.getByLabel("Startpasswort").fill(DS_START);
  await page.getByRole("dialog").getByRole("button", { name: "Anlegen" }).click();
  await page.getByRole("button", { name: "Rolle zuweisen" }).click();
  await dialog.getByLabel("Rolle").selectOption({ label: "Datenschutz E2E" });
  await dialog.getByLabel("Begründung").fill("E2E-Test Löschliste, zweite Person");
  await dialog.getByRole("button", { name: "Zuweisen" }).click();
  await expect(page.getByRole("cell", { name: "Datenschutz E2E" })).toBeVisible();
  await page.context().clearCookies();

  // Erste Person: ehemaliges Mitglied anlegen (Austritt 2021, also seit 01.01.2025 fällig), Auskunft, Vorschlag
  await loginMember(page);
  await page.goto("/app/mitglieder/neu");
  await page.getByLabel("Nachname").fill("Altmitglied");
  await page.getByLabel("Vorname").fill("Alfred");
  await page.getByLabel("E-Mail").first().fill("alfred.altmitglied@example.invalid");
  await page.getByRole("button", { name: "Mitgliedschaft", exact: true }).click();
  await page.getByLabel("Eintritt").fill("2015-04-01");
  await page.getByLabel("Austritt").fill("2021-03-31");
  await page.getByRole("button", { name: "Anlegen" }).click();
  await expect(page.getByRole("heading", { name: "Altmitglied, Alfred" })).toBeVisible();
  await expect(page).toHaveURL(/\/mitglieder\/[0-9a-f-]{36}$/);
  const memberUrl = page.url();
  const [disclosure] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("button", { name: "Auskunft (PDF)" }).click(),
  ]);
  expect(disclosure.suggestedFilename()).toMatch(/^Auskunft_.*\.pdf$/);
  expect(readFileSync((await disclosure.path())!).subarray(0, 5).toString()).toBe("%PDF-");

  // Menüpunkt im Bereich Mitglieder (die Gruppe ist auf der Mitgliedsmaske bereits aufgeklappt)
  const work = page.getByRole("navigation", { name: "Hauptnavigation" });
  await work.getByRole("link", { name: "Löschliste" }).click();
  await expect(page.getByRole("heading", { name: "Löschliste", level: 1 })).toBeVisible();
  const due = page.getByRole("table", { name: /Zur Löschung fällig/ }).getByRole("row", { name: /Altmitglied, Alfred/ });
  await expect(due).toContainText("01.01.2025");
  await expect(due).toContainText("Austritt 31.03.2021");
  await axe(page, "Löschliste");
  await due.getByRole("button", { name: "Vorschlagen" }).click();
  const propose = page.getByRole("dialog", { name: "Zur Löschung vorschlagen" });
  await propose.getByLabel(/Hinweis/).fill("Austritt 2021, keine offenen Posten");
  await axe(page, "Löschliste Vorschlag");
  await propose.getByRole("button", { name: "Vorschlagen" }).click();
  const proposal = page.getByRole("table", { name: /Offene Vorschläge/ }).getByRole("row", { name: /Altmitglied, Alfred/ });
  await expect(proposal).toContainText("wartet auf Freigabe durch eine zweite Person");
  await expect(proposal.getByRole("button", { name: "Freigeben" })).toBeDisabled(); // eigener Vorschlag
  await page.context().clearCookies();

  // Zweite Person gibt frei
  await page.goto("/app/");
  await page.getByRole("button", { name: "Lokales Konto" }).click();
  await page.getByLabel("Benutzername").fill(DS_USER);
  await submitLogin(page, DS_START);
  await page.getByLabel("Aktuelles Passwort").fill(DS_START);
  await page.getByLabel("Neues Passwort", { exact: true }).fill(DS_PW);
  await page.getByLabel("Neues Passwort wiederholen").fill(DS_PW);
  await page.getByRole("button", { name: "Passwort ändern" }).click();
  await expect(page.getByRole("navigation", { name: "Hauptnavigation" })).toBeVisible();
  await page.goto("/app/datenschutz/loeschliste");
  const open = page.getByRole("table", { name: /Offene Vorschläge/ }).getByRole("row", { name: /Altmitglied, Alfred/ });
  await expect(open).toContainText("bereit zur Freigabe");
  await open.getByRole("button", { name: "Freigeben" }).click();
  await expect(page.getByRole("dialog", { name: "Löschung freigeben" })).toContainText("nicht rückgängig");
  await axe(page, "Löschliste Freigabe");
  await page.getByRole("dialog", { name: "Löschung freigeben" }).getByRole("button", { name: "Endgültig löschen" }).click();
  const done = page.getByRole("table", { name: "Verlauf" }).getByRole("row").filter({ hasText: "ausgeführt" });
  await expect(done).toContainText("Person anonymisiert");
  await expect(done).toContainText("freigegeben: Dana Datenschutztest");
  await expect(page.getByRole("table", { name: /Offene Vorschläge/ })).toHaveCount(0);
  await page.context().clearCookies();

  // Die Mitgliedsmaske zeigt den anonymisierten Eintrag ohne Wiederherstellen
  await loginMember(page);
  await page.goto(memberUrl);
  await expect(page.getByRole("heading", { name: /Anonymisiert/ })).toBeVisible();
  await expect(page.getByText(/Anonymisiert am/)).toBeVisible();
  await expect(page.getByRole("button", { name: "Wiederherstellen" })).toHaveCount(0);
  await expect(page.getByText("Altmitglied")).toHaveCount(0);
  expect(problems).toEqual([]);
});

test("Mitgliederportal: aus, Rechtstexte, Voraussetzungen, einschalten, öffentliche Seite mobil (0.6.0, V-P-01, W-1)", async ({
  page,
  browser,
}) => {
  test.setTimeout(120_000);
  const problems = watchProblems(page);
  // Öffentlich, ohne Anmeldung und mit Telefonbreite: ausgeschaltet
  const visitor = await browser.newContext({
    viewport: { width: 360, height: 740 },
  });
  const pub = await visitor.newPage();
  const pubProblems = watchProblems(pub);
  await pub.goto("/app/portal.html");
  await expect(
    pub.getByText("Das Portal ist derzeit nicht verfügbar."),
  ).toBeVisible();
  await expect(pub.getByRole("link", { name: "Impressum" })).toHaveCount(0);
  await axe(pub, "Portal ausgeschaltet");

  await loginWithCode(page);
  await page.goto("/app/admin/portal");
  await expect(
    page.getByRole("heading", { name: "Mitgliederportal", level: 1 }),
  ).toBeVisible();
  await expect(page.getByText("ausgeschaltet", { exact: true })).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Portal einschalten" }),
  ).toBeDisabled();
  await expect(page.getByText("Gültige Fassung: Satzung")).toBeVisible();
  await axe(page, "Portal-Einstellungen");

  // Rechtstexte hochladen (erfundene Mini-PDFs)
  const yesterday = new Date(Date.now() - 86_400_000)
    .toISOString()
    .slice(0, 10);
  const pdf = Buffer.from(
    "%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\ntrailer << /Root 1 0 R >>\n%%EOF\n",
  );
  for (const [kind, label] of [
    ["Satzung", "Fassung vom 01.01.2026"],
    ["Beitragsordnung", "Fassung vom 01.01.2026"],
    ["Datenschutzhinweise", "Stand Dezember 2026"],
  ]) {
    await page.getByRole("button", { name: "Neue Fassung hochladen" }).click();
    const dlg = page.getByRole("dialog", {
      name: "Neue Fassung eines Rechtstexts",
    });
    await dlg.getByLabel("Art").selectOption({ label: kind });
    await dlg.getByLabel("Bezeichnung der Fassung").fill(label);
    await dlg.getByLabel("Gültig ab").fill(yesterday);
    await dlg
      .getByLabel(/PDF-Datei/)
      .setInputFiles({
        name: `${kind}.pdf`,
        mimeType: "application/pdf",
        buffer: pdf,
      });
    await dlg.getByRole("button", { name: "Hochladen" }).click();
    await expect(dlg).toBeHidden();
  }
  await expect(
    page.locator("tbody tr").filter({ hasText: "gilt heute" }),
  ).toHaveCount(3);
  await expect(page.getByText("Gültige Fassung: Satzung")).toHaveCount(0);

  // Voraussetzungen: Impressumsangaben, öffentliche Adresse, E-Mail-Versand (Relay ohne Zustellung im Test)
  await page.goto("/app/admin/organisation");
  await page.getByLabel("Straße und Hausnummer").fill("Musterweg 1");
  await page.getByLabel("PLZ").fill("01234");
  await page.getByLabel("Ort", { exact: true }).fill("Beispielstadt");
  await page
    .getByLabel("E-Mail", { exact: true })
    .fill("info@musterverein.example");
  await page.getByRole("button", { name: "Person hinzufügen" }).click();
  const rep = page.locator("ul.plain li").last();
  await rep.getByLabel("Name").fill("Erika Beispiel");
  await rep.getByLabel("Funktion").fill("1. Vorsitz");
  await page.getByRole("button", { name: "Speichern", exact: true }).click();
  await expect(page.getByText("Gespeichert.")).toBeVisible();
  await page.goto("/app/admin/einstellungen");
  await page
    .getByLabel("Öffentliche Adresse der Anwendung")
    .fill("https://verein.example");
  await page.getByRole("button", { name: "Speichern", exact: true }).click();
  await expect(page.getByText("Gespeichert.", { exact: false })).toBeVisible();
  await page.goto("/app/admin/e-mail");
  await page.getByLabel("E-Mail-Versand eingeschaltet").check();
  await page.getByLabel("Server").fill(SMTP_HOST);
  await page.getByLabel("Port").fill("1025");
  await page
    .getByLabel("Verbindungssicherheit")
    .selectOption("none_internal_relay");
  await page.getByLabel(/ausschließlich im internen Netz erreichbar/).check();
  await page.getByLabel("Absenderadresse").fill("verein@musterverein.example");
  await page.getByRole("button", { name: "Speichern", exact: true }).click();
  await expect(page.getByText("Gespeichert.")).toBeVisible();

  // Einschalten
  await page.goto("/app/admin/portal");
  await expect(page.getByText("Zum Einschalten fehlt noch:")).toHaveCount(0);
  await page
    .getByLabel("Begrüßung auf der Startseite")
    .fill(
      "Willkommen beim Musterverein.\n\nHier finden Sie Satzung und Ordnungen.",
    );
  await page.getByRole("button", { name: "Speichern", exact: true }).click();
  await expect(page.getByText("Gespeichert.")).toBeVisible();
  await page.getByRole("button", { name: "Portal einschalten" }).click();
  await expect(page.getByText("Das Portal ist eingeschaltet.", { exact: true })).toBeVisible();

  // Öffentliche Seite: Begrüßung, Rechtstexte, Impressum – ohne Anmeldung, ohne externe Anfragen
  await pub.goto("/app/portal.html");
  await expect(
    pub.getByRole("heading", { name: "Willkommen", level: 1 }),
  ).toBeVisible();
  await expect(
    pub.getByText("Hier finden Sie Satzung und Ordnungen."),
  ).toBeVisible();
  await expect(
    pub.getByRole("link", { name: "Satzung (PDF)" }),
  ).toHaveAttribute("href", /\/api\/public\/v1\/portal\/documents\/satzung/);
  await expect(
    pub.getByRole("link", { name: "Datenschutzhinweise (PDF)" }).first(),
  ).toBeVisible();
  const res = await pub.request.get("/api/public/v1/portal/documents/satzung");
  expect(res.status()).toBe(200);
  expect(res.headers()["content-type"]).toBe("application/pdf");
  await axe(pub, "Portal Startseite");
  await pub.getByRole("link", { name: "Impressum" }).click();
  await expect(
    pub.getByRole("heading", { name: "Impressum", level: 1 }),
  ).toBeVisible();
  await expect(pub.getByText("Musterweg 1")).toBeVisible();
  await expect(pub.getByText("Erika Beispiel (1. Vorsitz)")).toBeVisible();
  await axe(pub, "Portal Impressum");
  // Seite passt in Telefonbreite: kein waagerechtes Scrollen
  expect(
    await pub.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(360);
  // Die öffentliche Seite kennt keine Anmeldung der internen Anwendung
  expect((await visitor.cookies()).length).toBe(0);

  // Wieder ausschalten
  await page.getByRole("button", { name: "Portal ausschalten" }).click();
  await expect(page.getByText("Das Portal ist ausgeschaltet.", { exact: true })).toBeVisible();
  await pub.goto("/app/portal.html");
  await expect(
    pub.getByText("Das Portal ist derzeit nicht verfügbar."),
  ).toBeVisible();
  await visitor.close();
  expect(problems).toEqual([]);
  expect(pubProblems).toEqual([]);
});

// ------------------------------------------------------------------------- Phase 0.6.1: Aufnahmeantrag

/** Text der neuesten E-Mail an eine Adresse aus der E-Mail-Simulation (Mailpit); wartet auf die Zustellung. */
async function mailTo(request: APIRequestContext, address: string, subject: RegExp): Promise<string> {
  for (let i = 0; i < 60; i++) {
    const res = await request.get(`${MAILPIT}/api/v1/search?query=${encodeURIComponent(`to:${address}`)}`);
    if (res.ok()) {
      const data = await res.json();
      const hit = (data.messages ?? []).find((m: { Subject: string }) => subject.test(m.Subject));
      if (hit) {
        const msg = await (await request.get(`${MAILPIT}/api/v1/message/${hit.ID}`)).json();
        return msg.Text as string;
      }
    }
    await new Promise((r) => setTimeout(r, 2000));
  }
  throw new Error(`Keine E-Mail an ${address} (${subject})`);
}

test("Aufnahmeantrag: Pool im Portal, Antrag mobil, Bestätigung per E-Mail, Annahme legt Mitglied an (0.6.1, V-P-02)", async ({
  page,
  browser,
  request,
}) => {
  test.setTimeout(240_000);
  const problems = watchProblems(page);
  // Portal wieder einschalten (Voraussetzungen aus dem Test zu 0.6.0)
  await loginWithCode(page);
  await page.goto("/app/admin/portal");
  await page.getByLabel(/Sammelpostfach/).fill("antraege@musterverein.example");
  await page.getByRole("button", { name: "Speichern", exact: true }).click();
  await expect(page.getByText("Gespeichert.")).toBeVisible();
  await page.getByRole("button", { name: "Portal einschalten" }).click();
  await expect(page.getByText("Das Portal ist eingeschaltet.", { exact: true })).toBeVisible();
  await page.context().clearCookies();

  // Beitragsverwaltung: Normaltarif im Portal anbieten
  await loginMember(page);
  await page.goto("/app/beitraege");
  await page.getByRole("row", { name: /Normaltarif/ }).getByRole("button", { name: "Bearbeiten" }).click();
  const poolDlg = page.getByRole("dialog");
  await poolDlg.getByLabel("Im Portal anbieten (im Aufnahmeantrag wählbar)").check();
  await axe(page, "Pooleintrag mit Portal-Kennzeichen");
  await poolDlg.getByRole("button", { name: "Speichern", exact: true }).click();
  await expect(poolDlg).toBeHidden();

  // Öffentlich, Telefonbreite: Antrag stellen (erfundene Angaben)
  const visitor = await browser.newContext({ viewport: { width: 360, height: 740 } });
  const pub = await visitor.newPage();
  const pubProblems = watchProblems(pub);
  await pub.goto("/app/portal.html");
  await pub.getByRole("link", { name: "Aufnahmeantrag stellen" }).click();
  await expect(pub.getByRole("heading", { name: "Aufnahmeantrag", level: 1 })).toBeVisible();
  await expect(pub.getByText(/Normaltarif/)).toBeVisible();
  await expect(pub.getByText(/Ermäßigt/)).toHaveCount(0);
  // Pflichtfelder fehlen: Fehler je Feld
  await pub.waitForTimeout(5500); // Mindestausfüllzeit
  await pub.getByRole("button", { name: "Antrag absenden" }).click();
  await expect(pub.getByText("Bitte prüfen Sie die markierten Eingaben.")).toBeVisible();
  await axe(pub, "Aufnahmeantrag mit Fehlern");
  await pub.getByLabel("Anrede *").selectOption("Frau");
  await pub.getByLabel("Vorname *").fill("Paula");
  await pub.getByLabel("Nachname *").fill("Portalprobe");
  await pub.getByLabel("Geburtsdatum *").fill("1990-05-17");
  await pub.getByLabel("Straße und Hausnummer *").fill("Testgasse 3");
  await pub.getByLabel("PLZ *").fill("01234");
  await pub.getByLabel("Ort *").fill("Beispielstadt");
  await pub.getByLabel("E-Mail-Adresse *").fill("paula.portalprobe@beispiel.example");
  await pub.getByRole("radio", { name: /Normaltarif/ }).check();
  await pub.getByLabel(/Freiwilliger zusätzlicher Betrag/).fill("5");
  await pub.getByRole("radio", { name: "Lastschrift" }).check();
  await pub.getByLabel("IBAN *").fill("DE89 3704 0044 0532 0130 00");
  for (const doc of ["Satzung", "Beitragsordnung", "Datenschutzhinweise"])
    await pub.getByRole("checkbox", { name: new RegExp(`${doc} \\(PDF`) }).check();
  await axe(pub, "Aufnahmeantrag ausgefüllt");
  expect(await pub.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(360);
  await pub.getByRole("button", { name: "Antrag absenden" }).click();
  await expect(pub.getByText(/Bestätigungslink/)).toBeVisible();

  // Bestätigung per E-Mail (Simulation): Link öffnen, erst der Klick bestätigt
  const confirmMail = await mailTo(request, "paula.portalprobe@beispiel.example", /bestätigen/);
  expect(confirmMail).not.toContain("DE89");
  const link = /https?:\/\/\S+seite=bestaetigen#t=[A-Za-z0-9_-]+/.exec(confirmMail)?.[0];
  expect(link).toBeTruthy();
  await pub.goto(`/app/portal.html${new URL(link as string).search}${new URL(link as string).hash}`);
  await pub.getByRole("button", { name: "Antrag bestätigen" }).click();
  await expect(pub.getByText(/Ihr Antrag ist eingegangen/)).toBeVisible();
  await axe(pub, "Antrag bestätigt");
  expect((await visitor.cookies()).length).toBe(0);

  // Mitgliederverwaltung: Antrag prüfen und annehmen
  const work = page.getByRole("navigation", { name: "Hauptnavigation" });
  await work.getByRole("button", { name: "Mitglieder" }).click();
  await work.getByRole("link", { name: "Aufnahmeanträge" }).click();
  await expect(page.getByRole("heading", { name: "Aufnahmeanträge", level: 1 })).toBeVisible();
  await axe(page, "Aufnahmeanträge");
  await page.getByRole("row", { name: /Portalprobe/ }).getByRole("link").click();
  await expect(page.getByText(/Lastschrift, IBAN DE89/)).toBeVisible();
  await expect(page.getByText("DE89370400440532013000")).toHaveCount(0);
  await axe(page, "Aufnahmeantrag Details");
  await page.getByRole("button", { name: "Prüfung beginnen" }).click();
  await expect(page.getByText("in Prüfung", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Annehmen …" }).click();
  const acc = page.getByRole("dialog", { name: /annehmen/ });
  await expect(acc.getByLabel("Nachname")).toHaveValue("Portalprobe");
  await axe(page, "Antrag annehmen");
  await acc.getByRole("button", { name: "Annehmen und Mitglied anlegen" }).click();
  await expect(page.getByRole("heading", { name: /Portalprobe/ })).toBeVisible();
  const welcome = await mailTo(request, "paula.portalprobe@beispiel.example", /angenommen/);
  expect(welcome).toMatch(/Mitgliedsnummer: \S+/);
  expect(welcome).not.toContain("DE89");
  await page.goto("/app/mitglieder/antraege");
  await expect(page.getByText("Keine Anträge.")).toBeVisible();
  await visitor.close();
  expect(problems).toEqual([]);
  expect(pubProblems).toEqual([]);
});


// ------------------------------------------------------------------------- Phase 0.6.2: Beitragsänderung

test("Beitragsänderung: Link an hinterlegte E-Mail, Antrag mobil, Genehmigung als „Ändern ab“ (0.6.2, V-P-03)", async ({
  page,
  browser,
  request,
}) => {
  test.setTimeout(240_000);
  const problems = watchProblems(page);
  // Mitglied aus dem Test zu 0.6.1 (erfundene Person); Nummer aus der Willkommens-E-Mail
  const email = "paula.portalprobe@beispiel.example";
  const welcome = await mailTo(request, email, /angenommen/);
  const number = /Mitgliedsnummer: (\S+)/.exec(welcome)?.[1] as string;
  expect(number).toBeTruthy();

  const visitor = await browser.newContext({ viewport: { width: 360, height: 740 } });
  const pub = await visitor.newPage();
  const pubProblems = watchProblems(pub);
  await pub.goto("/app/portal.html");
  await pub.getByRole("link", { name: "Beitragsänderung beantragen" }).click();
  await expect(pub.getByRole("heading", { name: "Beitrag ändern", level: 1 })).toBeVisible();
  await axe(pub, "Beitragsänderung Link anfordern");
  await pub.waitForTimeout(5500); // Mindestausfüllzeit
  // Falsche Adresse: dieselbe Antwort, keine E-Mail
  await pub.getByLabel("Mitgliedsnummer *").fill(number);
  await pub.getByLabel("E-Mail-Adresse *").fill("jemand.anderes@beispiel.example");
  await pub.getByRole("button", { name: "Link anfordern" }).click();
  await expect(pub.getByText(/Wenn Mitgliedsnummer und E-Mail-Adresse zu einer Mitgliedschaft passen/)).toBeVisible();
  await pub.goto("/app/portal.html?seite=aenderung");
  await pub.waitForTimeout(5500);
  await pub.getByLabel("Mitgliedsnummer *").fill(number);
  await pub.getByLabel("E-Mail-Adresse *").fill(email);
  await pub.getByRole("button", { name: "Link anfordern" }).click();
  await expect(pub.getByText(/Wenn Mitgliedsnummer und E-Mail-Adresse zu einer Mitgliedschaft passen/)).toBeVisible();

  const linkMail = await mailTo(request, email, /Link zur Beitragsänderung/);
  const link = /https?:\/\/\S+seite=aenderung#t=[A-Za-z0-9_-]+/.exec(linkMail)?.[0];
  expect(link).toBeTruthy();
  await pub.goto(`/app/portal.html${new URL(link as string).search}${new URL(link as string).hash}`);
  await expect(pub.getByText(/Bisheriger Beitrag:/)).toContainText("Normaltarif");
  await expect(pub.getByText(/zuzüglich 5,00/)).toBeVisible();
  await pub.getByLabel(/Freiwilliger zusätzlicher Betrag/).fill("8");
  await axe(pub, "Beitragsänderung ausgefüllt");
  expect(await pub.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(360);
  await pub.getByRole("button", { name: "Antrag absenden" }).click();
  await expect(pub.getByText(/Ihr Antrag auf Beitragsänderung ist eingegangen/)).toBeVisible();
  expect((await visitor.cookies()).length).toBe(0);
  expect(await mailTo(request, email, /Beitragsänderung .* ist eingegangen/)).toContain("Referenz");

  // Mitgliederverwaltung: prüfen und genehmigen
  await loginMember(page);
  const work = page.getByRole("navigation", { name: "Hauptnavigation" });
  await work.getByRole("button", { name: "Mitglieder" }).click();
  await work.getByRole("link", { name: "Beitragsänderungen" }).click();
  await expect(page.getByRole("heading", { name: "Beitragsänderungen", level: 1 })).toBeVisible();
  await axe(page, "Beitragsänderungen");
  await page.getByRole("row", { name: /Portalprobe/ }).getByRole("link").first().click();
  await expect(page.getByText(/Frühestens/)).toBeVisible();
  await axe(page, "Beitragsänderung Details");
  await page.getByRole("button", { name: "Genehmigen …" }).click();
  const dlg = page.getByRole("dialog", { name: /genehmigen/ });
  await axe(page, "Beitragsänderung genehmigen");
  await dlg.getByRole("button", { name: "Genehmigen", exact: true }).click();
  await expect(page.getByText(/Genehmigt .* gültig ab/)).toBeVisible();
  const approved = await mailTo(request, email, /wurde genehmigt/);
  expect(approved).toContain("zuzüglich 8,00");
  await page.goto("/app/mitglieder/beitragsaenderungen");
  await expect(page.getByText("Keine Anträge.")).toBeVisible();
  await visitor.close();
  expect(problems).toEqual([]);
  expect(pubProblems).toEqual([]);
});

test("Zwei-Faktor je Konto: Administration verlangt sie, nächste Anmeldung verlangt die Einrichtung (0.6.4, OE-34)", async ({
  page,
  browser,
}) => {
  const user = "e2e.zweifaktor";
  const start = "Start-Passwort-2FA-E2E-2026";
  const pw = "Zweifaktor-Passwort-E2E-2026";
  await loginWithCode(page);
  await page.goto("/app/admin/benutzer");
  await page.getByRole("button", { name: "Lokales Konto anlegen" }).click();
  await page.getByLabel("Benutzername").fill(user);
  await page.getByLabel("Vorname").fill("Zora");
  await page.getByLabel("Nachname").fill("Zweifaktortest");
  await page.getByLabel("Startpasswort").fill(start);
  await page.getByRole("dialog").getByRole("button", { name: "Anlegen" }).click();
  await page.getByRole("button", { name: "Zwei-Faktor verlangen" }).click();
  const confirm = page.getByRole("dialog", { name: "Bitte bestätigen" });
  await expect(confirm).toContainText("bei der nächsten Anmeldung muss die Person sie einrichten");
  await confirm.getByRole("button", { name: "Bestätigen" }).click();
  await expect(page.getByText("Zwei-Faktor-Anmeldung wird verlangt.")).toBeVisible();
  await expect(page.getByText("verlangt durch die Administration")).toBeVisible();
  await expect(page.getByRole("button", { name: "Zwei-Faktor nicht mehr verlangen" })).toBeVisible();
  await page.goto("/app/admin/benutzer");
  await expect(page.getByRole("row", { name: /Zweifaktortest/ })).toContainText("Verlangt, nicht eingerichtet");
  await axe(page, "Benutzerliste mit Zwei-Faktor");

  // Die Person meldet sich an: erst Passwort ändern, dann Zwei-Faktor einrichten, vorher kein Zugriff
  const context = await browser.newContext();
  const other = await context.newPage();
  await other.goto("/app/");
  await other.getByRole("button", { name: "Lokales Konto" }).click();
  await other.getByLabel("Benutzername").fill(user);
  await submitLogin(other, start);
  await other.getByLabel("Aktuelles Passwort").fill(start);
  await other.getByLabel("Neues Passwort", { exact: true }).fill(pw);
  await other.getByLabel("Neues Passwort wiederholen").fill(pw);
  await other.getByRole("button", { name: "Passwort ändern" }).click();
  await expect(other.getByRole("heading", { name: "Zwei-Faktor-Anmeldung einrichten" })).toBeVisible();
  await other.getByRole("button", { name: "Einrichtung starten" }).click();
  const own = (await other.locator("code").first().innerText()).trim();
  await other.getByLabel("Code aus der App").fill(totp(own));
  await other.getByRole("button", { name: "Aktivieren" }).click();
  await expect(other.locator(".codes li")).toHaveCount(8);
  await other.getByRole("button", { name: /Codes gesichert/ }).click();
  await other.goto("/app/konto");
  await expect(other.getByText("Sie können sie nicht selbst abschalten")).toBeVisible();
  await expect(other.getByRole("button", { name: "Deaktivieren" })).toHaveCount(0);
  await context.close();
});

test("Rundschreiben: Verteiler aus der Mitgliederliste, Platzhalterprüfung, Vorschau, Versand, Kommunikation am Kontakt (0.7.4, V-M-05, G-1 bis G-8)", async ({
  page,
}) => {
  const problems = watchProblems(page);
  await loginMember(page);
  const work = page.getByRole("navigation", { name: "Hauptnavigation" });
  await work.getByRole("button", { name: "Mitglieder" }).click();
  await work.getByRole("link", { name: "Mitglieder und Kontakte" }).click();
  await page.getByRole("button", { name: "Als Verteiler speichern" }).click();
  const dlg = page.getByRole("dialog", { name: "Als Verteiler speichern" });
  await dlg.getByLabel("Name").fill("E2E Alle Mitglieder");
  await dlg.getByRole("button", { name: "Speichern" }).click();
  await expect(dlg.getByText(/Verteiler „E2E Alle Mitglieder“ gespeichert/)).toBeVisible();
  await dlg.getByRole("button", { name: "Schließen" }).click();

  await work.getByRole("link", { name: "Rundschreiben" }).click();
  await expect(page.getByRole("heading", { name: "Rundschreiben", level: 1 })).toBeVisible();
  await expect(page.getByRole("row", { name: /E2E Alle Mitglieder/ })).toBeVisible();
  await axe(page, "Rundschreiben");
  await page.getByRole("row", { name: /E2E Alle Mitglieder/ }).getByRole("button", { name: "Rundschreiben" }).click();
  await expect(page.getByRole("heading", { name: /Rundschreiben \(Entwurf\)/ })).toBeVisible();
  await page.getByLabel("Betreff").fill("Einladung zur Mitgliederversammlung");
  await page.getByLabel("Text", { exact: true }).fill("{briefanrede},\nIhre IBAN: {iban}");
  await page.getByRole("button", { name: "Speichern" }).click();
  await expect(page.getByText("Text: Unbekannter Platzhalter {iban}")).toBeVisible();
  await expect(page.getByRole("button", { name: "Versenden …" })).toBeDisabled();
  await page.getByLabel("Text", { exact: true }).fill("{briefanrede},\nwir laden Sie herzlich ein.\n\n{vereinsname}");
  await page.getByRole("button", { name: "Speichern" }).click();
  await expect(page.getByText(/Text für .* \(E-Mail\)/)).toBeVisible();
  await expect(page.getByRole("status").filter({ hasText: /Empfänger: \d+ per E-Mail, \d+ per Brief/ })).toBeVisible();
  await axe(page, "Rundschreiben-Entwurf");
  await page.getByRole("button", { name: "Versenden …" }).click();
  const send = page.getByRole("dialog", { name: "Rundschreiben versenden" });
  const go = send.getByRole("button", { name: /An \d+ Empfänger versenden/ });
  await expect(go).toBeDisabled();
  await send.getByLabel("Ich habe Text, Anhänge und Empfänger geprüft.").check();
  await go.click();
  await expect(page.getByText(/Versendet als RS-\d{4}-0001/)).toBeVisible();
  await expect(page.getByRole("heading", { name: /Rundschreiben RS-\d{4}-0001/ })).toBeVisible();
  await expect(page.getByRole("heading", { name: /Empfänger \(\d+\)/ })).toBeVisible();

  // Kommunikation am Kontakt: erhaltenes Rundschreiben, Einwilligung mit Pflicht zur Herkunft
  await page.getByRole("table").last().getByRole("link").first().click();
  await page.getByRole("button", { name: "Kommunikation", exact: true }).click();
  await expect(page.getByRole("row", { name: /Einladung zur Mitgliederversammlung/ })).toBeVisible();
  await page.getByLabel("Erteilt am").fill("2026-12-01");
  await page.getByRole("button", { name: "Speichern" }).click();
  await expect(page.getByText("Bitte angeben, wie die Einwilligung erteilt wurde")).toBeVisible();
  await page.getByLabel("Herkunft der Einwilligung").fill("Anmeldebogen (Test)");
  await page.getByRole("button", { name: "Speichern" }).click();
  await expect(page.getByText("Einwilligung gültig.")).toBeVisible();
  await expect(page.getByText("Gespeichert.")).toBeVisible();
  await axe(page, "Kommunikation am Kontakt");
  expect(problems).toEqual([]);
});

test("Gruppen, Haushalt und Ehrungen: Stammdaten, Zuordnung am Kontakt, Filter der Mitgliederliste (0.7.5, V-M-04, I-1 bis I-8)", async ({
  page,
}) => {
  const problems = watchProblems(page);
  await loginMember(page);
  const work = page.getByRole("navigation", { name: "Hauptnavigation" });
  await work.getByRole("button", { name: "Mitglieder" }).click();
  // Stammdaten: Gruppe mit Untergruppe, Ehrungsart
  await work.getByRole("link", { name: "Gruppen" }).click();
  await expect(page.getByRole("heading", { name: "Gruppen", level: 1 })).toBeVisible();
  await page.getByRole("button", { name: "Neue Gruppe" }).click();
  let dlg = page.getByRole("dialog", { name: "Neue Gruppe" });
  await dlg.getByLabel("Bezeichnung").fill("E2E Abteilung Musik");
  await dlg.getByLabel("Art (optional)").fill("Abteilung");
  await dlg.getByRole("button", { name: "Speichern" }).click();
  await expect(dlg).toBeHidden();
  await page.getByRole("button", { name: "Neue Gruppe" }).click();
  dlg = page.getByRole("dialog", { name: "Neue Gruppe" });
  await dlg.getByLabel("Bezeichnung").fill("E2E Chor");
  await dlg.getByLabel("Gehört zu (optional)").selectOption({ label: "E2E Abteilung Musik" });
  await dlg.getByRole("button", { name: "Speichern" }).click();
  await expect(page.getByRole("row", { name: /E2E Abteilung Musik › E2E Chor/ })).toBeVisible();
  await axe(page, "Gruppen");
  await work.getByRole("link", { name: "Ehrungen" }).click();
  await page.getByRole("button", { name: "Neue Ehrungsart" }).click();
  dlg = page.getByRole("dialog", { name: "Neue Ehrungsart" });
  await dlg.getByLabel("Bezeichnung").fill("E2E Ehrennadel");
  await dlg.getByLabel("Ab Jahren Mitgliedschaft (optional)").fill("10");
  await dlg.getByRole("button", { name: "Speichern" }).click();
  await expect(page.getByRole("row", { name: /E2E Ehrennadel/ })).toBeVisible();
  await expect(page.getByLabel("Jahre (durch Komma getrennt)")).toHaveValue("10, 25, 40, 50, 60");
  await axe(page, "Ehrungen");

  // Am Kontakt: Gruppe, Haushalt, Ehrung
  await work.getByRole("link", { name: "Mitglieder und Kontakte" }).click();
  await page.getByRole("table").getByRole("link").first().click();
  await page.getByRole("button", { name: "Gruppen", exact: true }).click();
  await page.getByRole("button", { name: "Gruppe zuordnen" }).click();
  dlg = page.getByRole("dialog", { name: "Gruppe zuordnen" });
  await dlg.getByLabel("Gruppe").selectOption({ label: "E2E Abteilung Musik › E2E Chor" });
  await dlg.getByRole("button", { name: "Speichern" }).click();
  await expect(page.getByRole("row", { name: /E2E Chor.*aktuell/ })).toBeVisible();
  await page.getByRole("button", { name: "Familie & Vertretung" }).click();
  await page.getByRole("button", { name: "Neuen Haushalt anlegen" }).click();
  dlg = page.getByRole("dialog", { name: "Neuen Haushalt anlegen" });
  await dlg.getByLabel("Bezeichnung").fill("E2E Familie");
  await dlg.getByRole("button", { name: "Speichern" }).click();
  await expect(page.getByRole("heading", { name: "Haushalt: E2E Familie" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Gesetzliche Vertretung" })).toBeVisible();
  await axe(page, "Familie und Vertretung");
  await page.getByRole("button", { name: "Ehrungen", exact: true }).click();
  await page.getByRole("button", { name: "Ehrung eintragen" }).click();
  dlg = page.getByRole("dialog", { name: "Ehrung eintragen" });
  await dlg.getByLabel("Ehrung").selectOption({ label: "E2E Ehrennadel" });
  await dlg.getByLabel("Verliehen am").fill("2026-05-01");
  await dlg.getByRole("button", { name: "Speichern" }).click();
  await expect(page.getByRole("row", { name: /E2E Ehrennadel.*01\.05\.2026/ })).toBeVisible();
  await axe(page, "Ehrungen am Kontakt");
  await page.getByRole("button", { name: "Historie", exact: true }).click();
  await expect(page.getByRole("row", { name: /Gruppe/ }).first()).toBeVisible();
  await expect(page.getByRole("row", { name: /Haushalt/ }).first()).toBeVisible();

  // Filter der Mitgliederliste
  await work.getByRole("link", { name: "Mitglieder und Kontakte" }).click();
  await page.getByLabel("Gruppe (heute, mit Untergruppen)").selectOption({ label: "E2E Abteilung Musik" });
  await expect(page.getByRole("status").filter({ hasText: /^1 Eintrag/ })).toBeVisible();
  await page.getByLabel("Gruppe (heute, mit Untergruppen)").selectOption({ label: "–" });
  await page.getByLabel("Haushalt").selectOption({ label: "gehört einem Haushalt an" });
  await expect(page.getByRole("status").filter({ hasText: /^1 Eintrag/ })).toBeVisible();
  expect(problems).toEqual([]);
});

test("Budgets und Steuerberatung: Budget anlegen, Plan-Ist, Kontonummer pflegen, Exportstand (0.7.6, V-A-03, BU-1 bis BU-8)", async ({
  page,
}) => {
  const problems = watchProblems(page);
  await loginMember(page);
  const work = page.getByRole("navigation", { name: "Hauptnavigation" });
  await work.getByRole("button", { name: "Finanzen" }).click();
  await work.getByRole("link", { name: "Budgets" }).click();
  await expect(page.getByRole("heading", { name: "Budgets", level: 1 })).toBeVisible();
  await page.getByRole("button", { name: "Budget anlegen" }).click();
  const dlg = page.getByRole("dialog", { name: /Budget anlegen/ });
  await dlg.getByLabel("Kosten-/Erlösart").selectOption({ label: "A10 › A10.03 Telefon/Internet" });
  await dlg.getByLabel("Planbetrag (€)").fill("100,00");
  await axe(page, "Budget anlegen");
  await dlg.getByRole("button", { name: "Anlegen" }).click();
  await expect(dlg).toBeHidden();
  const row = page.getByRole("row", { name: /A10\.03 Telefon\/Internet/ });
  await expect(row).toContainText("100,00");
  await expect(page.getByLabel("Warnschwelle in %")).toHaveValue("90");
  await axe(page, "Budgets");

  await work.getByRole("link", { name: "Steuerberatung" }).click();
  await expect(page.getByRole("heading", { name: "Export für die Steuerberatung", level: 1 })).toBeVisible();
  await expect(page.getByText(/Teilpositionen \(Einnahmen/)).toBeVisible();
  await page.getByLabel("Kontonummer A10.03 Telefon/Internet").fill("49A");
  await expect(page.getByText("Bitte nur Ziffern, höchstens 8 Stellen.")).toBeVisible();
  await page.getByLabel("Kontonummer A10.03 Telefon/Internet").fill("4920");
  await page.getByRole("button", { name: "Kontonummern speichern" }).click();
  await expect(page.getByText("Kontonummern gespeichert.")).toBeVisible();
  await expect(page.getByLabel("Kontonummer A10.03 Telefon/Internet")).toHaveValue("4920");
  await axe(page, "Steuerberatung");
  expect(problems).toEqual([]);
});

test("Datenübernahme: Stichtag, Abstimmungsprotokoll mit WISO-Werten, Begründungspflicht, Entwurf löschen (0.9.0, V-I-06, AT-15, M-1 bis M-8)", async ({
  page,
}) => {
  const problems = watchProblems(page);
  await loginMember(page);
  const work = page.getByRole("navigation", { name: "Hauptnavigation" });
  await work.getByRole("button", { name: "Finanzen" }).click();
  await work.getByRole("link", { name: "Datenübernahme" }).click();
  await expect(
    page.getByRole("heading", { name: "Datenübernahme", level: 1 }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Neues Protokoll" }),
  ).toBeDisabled();
  const cutoff = page.getByLabel("Stichtag", { exact: true });
  await cutoff.fill("2027-07-01");
  await expect(
    page.getByText("Der Stichtag muss ein Geschäftsjahresbeginn sein."),
  ).toBeVisible();
  await cutoff.fill("2027-01-01");
  await page.getByRole("button", { name: "Speichern" }).click();
  await expect(
    page.getByText(/Abrechnungsbeginn .*(nicht gesetzt|weicht)/).first(),
  ).toBeVisible();
  await axe(page, "Datenübernahme");

  await page.getByRole("button", { name: "Neues Protokoll" }).click();
  const dlg = page.getByRole("dialog", { name: "Neues Abstimmungsprotokoll" });
  await dlg.getByLabel("Bezeichnung").fill("Testmigration");
  await dlg.getByRole("button", { name: "Anlegen" }).click();
  await expect(
    page.getByRole("heading", { name: /Testmigration/, level: 1 }),
  ).toBeVisible();
  const contacts = page.getByRole("row", { name: /Kontakte insgesamt/ });
  await page
    .getByLabel("WISO-Wert: Kontakte insgesamt (ohne archivierte)")
    .fill("99999");
  await expect(contacts).toContainText("weicht ab");
  await page
    .getByLabel("Begründung: Kontakte insgesamt (ohne archivierte)")
    .fill("Fiktiver Vergleichswert");
  await axe(page, "Abstimmungsprotokoll");
  await page.getByRole("button", { name: "Vorlegen" }).click();
  await page
    .getByRole("dialog", { name: "Bitte bestätigen" })
    .getByRole("button", { name: "Bestätigen" })
    .click();
  await expect(page.getByText(/fehlt eine Begründung/)).toBeVisible();
  await expect(
    page.getByLabel("WISO-Wert: Kontakte insgesamt (ohne archivierte)"),
  ).toHaveValue("99999");

  await page.getByRole("button", { name: "Entwurf löschen" }).click();
  await page
    .getByRole("dialog", { name: "Bitte bestätigen" })
    .getByRole("button", { name: "Bestätigen" })
    .click();
  await expect(
    page.getByRole("heading", { name: "Datenübernahme", level: 1 }),
  ).toBeVisible();
  await expect(
    page.getByText("Noch keine Abstimmungsprotokolle."),
  ).toBeVisible();
  expect(problems).toEqual([]);
});

test("Bankanbindung (sys): Stand ohne Schalter, Produkt-ID, Bank nur aus der Positivliste (0.9.1, FT-1, FT-2, FT-6)", async ({
  page,
}) => {
  const problems = watchProblems(page);
  await loginWithCode(page);
  await page.goto("/app/admin/bankanbindung");
  await expect(
    page.getByRole("heading", { name: "Bankanbindung", level: 1 }),
  ).toBeVisible();
  // In der Testumgebung ist FinTS ausgeschaltet und die Positivliste leer: kein Abruf möglich
  await expect(page.getByText(/FinTS ist nicht verfügbar/)).toBeVisible();
  await expect(
    page.getByText("ausgeschaltet (Installationsdatei .env)"),
  ).toBeVisible();
  await axe(page, "Bankanbindung");

  // Erfundene Produkt-ID; angezeigt wird nur eine Kürzung
  await page.getByLabel("Produkt-ID", { exact: true }).fill("FIKTIV0000000000000001");
  await page.getByRole("button", { name: "Speichern" }).click();
  await expect(page.getByText(/hinterlegt \(FIK…/)).toBeVisible();
  await expect(page.getByText("FIKTIV0000000000000001")).toHaveCount(0);

  // Eine Bank, deren Server nicht in der Positivliste steht, wird abgelehnt
  await page.getByRole("button", { name: "Bank hinzufügen" }).click();
  await page.getByLabel("Name").fill("Beispielbank (fiktiv)");
  await page.getByLabel("Bankleitzahl").fill("12030000");
  await page.getByLabel("FinTS-Adresse").fill("https://fints.beispiel.example/");
  await page.getByRole("button", { name: "Speichern" }).last().click();
  await expect(page.getByText(/Positivliste/).first()).toBeVisible();
  await page.getByRole("button", { name: "Abbrechen" }).click();
  await expect(page.getByText("Noch keine Bank eingetragen.")).toBeVisible();

  await page.getByRole("button", { name: "Produkt-ID entfernen" }).click();
  await expect(page.getByText("nicht hinterlegt")).toBeVisible();
  expect(problems).toEqual([]);
});

test("Benachrichtigungen per E-Mail, Mitgliederliste als PDF, Hilfe-Verweis „?“ (0.9.2, TA-M08, V-M-01, TA-H07, NB-1 bis NB-4)", async ({
  page,
}) => {
  const problems = watchProblems(page);
  await loginMember(page);
  // Benutzereinstellungen: je Art „auch per E-Mail“, Voreinstellung aus
  await page.goto("/app/konto");
  const card = page.getByRole("region", { name: "Benachrichtigungen per E-Mail" });
  const portal = card.getByLabel("Anträge aus dem Mitgliederportal");
  await expect(portal).not.toBeChecked();
  await portal.check();
  await card.getByRole("button", { name: "Speichern" }).click();
  await expect(card.getByRole("button", { name: "Speichern" })).toBeDisabled();
  await page.reload();
  await expect(page.getByRole("region", { name: "Benachrichtigungen per E-Mail" }).getByLabel("Anträge aus dem Mitgliederportal")).toBeChecked();
  await axe(page, "Benutzereinstellungen");
  // Ausgangszustand wiederherstellen, damit der Test wiederholbar ist
  const again = page.getByRole("region", { name: "Benachrichtigungen per E-Mail" });
  await again.getByLabel("Anträge aus dem Mitgliederportal").uncheck();
  await again.getByRole("button", { name: "Speichern" }).click();
  await expect(again.getByRole("button", { name: "Speichern" })).toBeDisabled();

  // Mitgliederliste: „?“ öffnet den Handbuchabschnitt in einem neuen Tab
  await page.goto("/app/mitglieder");
  await expect(page.getByRole("heading", { name: "Mitglieder und Kontakte", level: 1 })).toBeVisible();
  const help = page.getByRole("link", { name: /Hilfe zu dieser Seite im Benutzerhandbuch/ });
  await expect(help).toHaveAttribute("href", "/app/admin/handbuch#6-1-liste");
  await expect(help).toHaveAttribute("target", "_blank");
  const [tab] = await Promise.all([page.context().waitForEvent("page"), help.click()]);
  await tab.waitForLoadState();
  await expect(tab.locator('[id="6-1-liste"]')).toBeVisible();
  await tab.close();

  // Liste als PDF mit den eingestellten Spalten
  const [download] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("button", { name: "Liste als PDF" }).click(),
  ]);
  expect(download.suggestedFilename()).toMatch(/^mitglieder-\d{4}-\d{2}-\d{2}\.pdf$/);
  expect(readFileSync((await download.path())!).subarray(0, 4).toString()).toBe("%PDF");
  expect(problems).toEqual([]);
});
