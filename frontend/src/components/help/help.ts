/**
 * Hilfe im Kontext (TA-H07, NB-4): Seite → Abschnitt des Handbuchs. Die Abschnittskennungen entsprechen den festen
 * Sprungmarken des Handbuchs (TA-H05); `help.test.ts` prüft, dass jede Kennung im Handbuch vorhanden ist.
 */

export type Book = "user" | "admin";

export interface HelpTarget {
  book: Book;
  section: string;
}

const u = (section: string): HelpTarget => ({ book: "user", section });
const a = (section: string): HelpTarget => ({ book: "admin", section });

/** Muster der Seitenpfade (ohne `/app`); `:x` steht für einen Pfadbestandteil. Die erste passende Zeile gilt. */
export const HELP: [string, HelpTarget][] = [
  ["/", u("1-anmeldung-und-startseite")],
  ["/konto", u("1-2-benutzereinstellungen")],
  ["/benachrichtigungen", u("2-benachrichtigungen")],
  ["/admin/software-info", u("3-software-info-und-handbuch")],
  ["/mitglieder", u("6-1-liste")],
  ["/mitglieder/rundschreiben", u("6-11-rundschreiben-und-verteiler-ab-0-7-4")],
  ["/mitglieder/rundschreiben/:x", u("6-11-rundschreiben-und-verteiler-ab-0-7-4")],
  ["/mitglieder/statistik", u("6-9-mitgliederstatistik-ab-0-7-0")],
  ["/mitglieder/funktionen", u("6-5-funktionen-im-verein-ab-0-3-7")],
  ["/mitglieder/gruppen", u("6-12-gruppen-und-abteilungen-ab-0-7-5")],
  ["/mitglieder/ehrungen", u("6-14-ehrungen-und-jubilaeen-ab-0-7-5")],
  ["/mitglieder/antraege", u("11-3-aufnahmeantraege-bearbeiten-ab-0-6-1")],
  ["/mitglieder/antraege/:x", u("11-3-aufnahmeantraege-bearbeiten-ab-0-6-1")],
  ["/mitglieder/beitragsaenderungen", u("11-5-beitragsaenderungen-bearbeiten-ab-0-6-2")],
  ["/mitglieder/beitragsaenderungen/:x", u("11-5-beitragsaenderungen-bearbeiten-ab-0-6-2")],
  ["/mitglieder/import", u("7-import")],
  ["/mitglieder/import/:x", u("7-import")],
  ["/mitglieder/:x", u("6-2-mitgliedsmaske")],
  ["/beitraege", u("8-1-pool-beitraege-und-spenden")],
  ["/abrechnung", u("8-5-rechnungen")],
  ["/erloese", u("8-7-erloese-und-rechnungen-ueber-erloese")],
  ["/abrechnung/druckliste", u("8-6-versand-und-druckliste")],
  ["/abrechnung/mahnungen", u("8-9-mahnungen-ab-0-7-1")],
  ["/abrechnung/einstellungen", u("8-beitraege-und-spenden")],
  ["/zuwendungen", u("8-10-zuwendungsbestaetigungen-ab-0-7-3")],
  ["/finanzen/konten", u("9-1-konten-und-kassen")],
  ["/finanzen/konten/:x", u("9-2-kassenbuch")],
  ["/finanzen/importe/:x", u("9-4-kontoauszuege-importieren-ab-0-4-1")],
  ["/finanzen/offene-posten", u("9-3-offene-posten")],
  ["/finanzen/beitrags-soll-ist", u("9-3a-beitrags-soll-ist-ab-0-7-0")],
  ["/finanzen/lastschriften", u("9-5-lastschriften-ab-0-4-2")],
  ["/finanzen/lastschriften/:x", u("9-5-lastschriften-ab-0-4-2")],
  ["/finanzen/zuordnung", u("9-6-zuordnungsvorschlaege-und-umbuchungen-ab-0-4-3")],
  ["/finanzen/bankzugaenge", u("9-7-bankzugaenge-und-umsatzabruf-ab-0-4-4-fints-ab-0-9-1")],
  ["/finanzen/klassifikation", u("10-1-klassifikation")],
  ["/finanzen/buchungen", u("10-2-buchungen-zuordnen")],
  ["/finanzen/abschluss", u("10-5-periodenabschluss-ab-0-5-1")],
  ["/finanzen/belege", u("10-6-belege-ab-0-5-2")],
  ["/finanzen/auswertungen", u("10-7-auswertungen-ab-0-5-3")],
  ["/finanzen/foerderprojekte", u("10-8-foerderprojekte-ab-0-5-4")],
  ["/finanzen/budgets", u("10-9-budgets-und-plan-ist-ab-0-7-6")],
  ["/finanzen/steuerberatung", u("10-10-export-fuer-die-steuerberatung-ab-0-7-6")],
  ["/datenuebernahme", u("10-11-datenuebernahme-aus-wiso-ab-0-9-0")],
  ["/datenuebernahme/:x", u("10-11-datenuebernahme-aus-wiso-ab-0-9-0")],
  ["/datenschutz/loeschliste", u("6-8-loeschliste-und-auskunft-ab-0-5-5")],
  ["/admin/verein", a("14-vereinseinstellungen-nummern-und-zusatzfelder")],
  ["/admin/portal", a("14a-mitgliederportal-ab-0-6-0")],
  ["/admin/benutzer", a("2-benutzer")],
  ["/admin/benutzer/:x", a("2-benutzer")],
  ["/admin/rollen", a("3-rollen-und-rechte")],
  ["/admin/organisation", a("5-organisation")],
  ["/admin/ldap", a("4-verzeichnisdienst-ldap-active-directory")],
  ["/admin/einstellungen", a("9-einstellungen")],
  ["/admin/bankanbindung", a("9-einstellungen")],
  ["/admin/protokoll", a("10-audit-protokoll")],
  ["/admin/system", a("11-systeminformationen")],
  ["/admin/e-mail", a("7-e-mail-versand-smtp")],
  ["/admin/e-mail/protokoll", a("6-versandprotokoll")],
  ["/admin/vorlagen", a("8-e-mail-vorlagen")],
];

function matches(pattern: string, path: string): boolean {
  const p = pattern.split("/");
  const s = path.split("/");
  return p.length === s.length && p.every((part, i) => part === ":x" || part === s[i]);
}

/** Abschnitt des Handbuchs zur Seite; `null`, wenn es keinen passenden gibt (z. B. auf dem Handbuch selbst). */
export function helpFor(pathname: string): HelpTarget | null {
  const path = pathname.length > 1 ? pathname.replace(/\/+$/, "") : pathname;
  // feste Pfade vor Mustern mit Platzhalter, damit z. B. /mitglieder/statistik nicht als Mitgliedsmaske gilt
  const exact = HELP.find(([p]) => p === path);
  if (exact) return exact[1];
  const pattern = HELP.find(([p]) => p.includes(":x") && matches(p, path));
  return pattern ? pattern[1] : null;
}

/** Pfad der Handbuchseite innerhalb der Anwendung (ohne `/app`). */
export function helpPath(t: HelpTarget): string {
  return `${t.book === "admin" ? "/admin/handbuch/administration" : "/admin/handbuch"}#${t.section}`;
}
