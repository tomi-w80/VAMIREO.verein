import type { IconName } from "./Icon";

export interface NavItem {
  to: string;
  label: string;
  perm?: string;
  /** Pfade, bei denen der Eintrag zusätzlich als aktiv gilt (z. B. Detailseiten). */
  match?: (path: string) => boolean;
}
export interface NavGroup {
  id: string;
  label: string;
  icon: IconName;
  items: NavItem[];
}
export interface NavLeaf extends NavItem {
  icon: IconName;
}
export type NavEntry = NavLeaf | NavGroup;

export const isGroup = (e: NavEntry): e is NavGroup => "items" in e;

/**
 * Fachlicher Bereich „verein“. Fachliche Menüpunkte (Rechnungen, SEPA, Bank, Buchhaltung) kommen erst mit
 * ihrer Umsetzung hinzu; es gibt keine Platzhalter (V-G-03).
 */
export const WORK_NAV: NavEntry[] = [
  { to: "/", label: "Übersicht", icon: "home" },
  {
    id: "mitglieder",
    label: "Mitglieder",
    icon: "users",
    items: [
      {
        to: "/mitglieder",
        label: "Mitglieder und Kontakte",
        perm: "members.read",
        match: (p) =>
          p.startsWith("/mitglieder/") &&
          !p.startsWith("/mitglieder/import") &&
          !p.startsWith("/mitglieder/funktionen") &&
          !p.startsWith("/mitglieder/gruppen") &&
          !p.startsWith("/mitglieder/ehrungen") &&
          !p.startsWith("/mitglieder/statistik") &&
          !p.startsWith("/mitglieder/rundschreiben") &&
          !p.startsWith("/mitglieder/antraege") &&
          !p.startsWith("/mitglieder/beitragsaenderungen"),
      },
      // 0.6.1: Aufnahmeanträge aus dem Mitgliederportal (V-P-02), nur mit portal.applications
      {
        to: "/mitglieder/antraege",
        label: "Aufnahmeanträge",
        perm: "portal.applications",
        match: (p) => p.startsWith("/mitglieder/antraege/"),
      },
      // 0.6.2: Beitragsänderungen aus dem Mitgliederportal (V-P-03), dasselbe Recht
      {
        to: "/mitglieder/beitragsaenderungen",
        label: "Beitragsänderungen",
        perm: "portal.applications",
        match: (p) => p.startsWith("/mitglieder/beitragsaenderungen/"),
      },
      { to: "/mitglieder/funktionen", label: "Funktionen", perm: "members.read" },
      // 0.7.5: Gruppen und Ehrungen (V-M-04)
      { to: "/mitglieder/gruppen", label: "Gruppen", perm: "members.read" },
      { to: "/mitglieder/ehrungen", label: "Ehrungen", perm: "members.read" },
      // 0.7.4: Rundschreiben und Verteiler (V-M-05)
      {
        to: "/mitglieder/rundschreiben",
        label: "Rundschreiben",
        perm: "members.communicate",
        match: (p) => p.startsWith("/mitglieder/rundschreiben/"),
      },
      // 0.7.0: Mitgliederstatistik (V-A-02)
      { to: "/mitglieder/statistik", label: "Statistik", perm: "members.read" },
      {
        to: "/mitglieder/import",
        label: "Import",
        perm: "members.import",
        match: (p) => p.startsWith("/mitglieder/import/"),
      },
      // 0.5.5: Löschliste nach dem Löschkonzept (OE-15), nur mit privacy.deletions
      { to: "/datenschutz/loeschliste", label: "Löschliste", perm: "privacy.deletions" },
    ],
  },
  {
    id: "beitraege",
    label: "Beiträge",
    icon: "euro",
    items: [
      { to: "/beitraege", label: "Beiträge und Spenden", perm: "contributions.read" },
      {
        to: "/abrechnung",
        label: "Rechnungen",
        perm: "billing.prepare|billing.approve|invoices.cancel|invoices.send",
      },
      { to: "/erloese", label: "Erlöse", perm: "revenues.write|billing.prepare|billing.approve" },
      { to: "/abrechnung/druckliste", label: "Druckliste", perm: "invoices.send" },
      {
        to: "/abrechnung/mahnungen",
        label: "Mahnungen",
        perm: "billing.prepare|billing.approve|invoices.send|billing.settings",
      },
      // 0.7.3: Spenden und Zuwendungsbestätigungen (V-S-01)
      { to: "/zuwendungen", label: "Zuwendungsbestätigungen", perm: "donations.manage|donations.confirm" },
      { to: "/abrechnung/einstellungen", label: "Abrechnungseinstellungen", perm: "billing.settings" },
    ],
  },
  {
    // 0.4.0 bis 0.4.4: Konten, Kassenbuch, offene Posten, Kontoauszüge, SEPA, Zuordnung, Bankabruf (Simulation);
    // 0.5.0: Buchungen mit Teilpositionen und Klassifikation; 0.5.1: Periodenabschluss
    id: "finanzen",
    label: "Finanzen",
    icon: "wallet",
    items: [
      {
        to: "/finanzen/konten",
        label: "Konten und Kassen",
        perm: "finance.read",
        match: (p) => p.startsWith("/finanzen/konten/"),
      },
      { to: "/finanzen/offene-posten", label: "Offene Posten", perm: "receivables.read|receivables.manage" },
      // 0.7.0: Beitrags-Soll/Ist (V-A-02)
      {
        to: "/finanzen/beitrags-soll-ist",
        label: "Beitrags-Soll/Ist",
        perm: "receivables.read|receivables.manage|accounting.read|accounting.export",
      },
      { to: "/finanzen/zuordnung", label: "Zuordnung", perm: "receivables.manage" },
      {
        to: "/finanzen/lastschriften",
        label: "Lastschriften",
        perm: "finance.read",
        match: (p) => p.startsWith("/finanzen/lastschriften/"),
      },
      { to: "/finanzen/bankzugaenge", label: "Bankzugänge", perm: "finance.banking.use" },
      {
        to: "/finanzen/buchungen",
        label: "Buchungen",
        perm: "accounting.read|accounting.write|accounting.master_data|accounting.finalize",
      },
      {
        to: "/finanzen/belege",
        label: "Belege",
        perm: "accounting.read|accounting.write|accounting.finalize|accounting.close|documents.write",
      },
      {
        to: "/finanzen/auswertungen",
        label: "Auswertungen",
        perm: "accounting.read|accounting.write|accounting.finalize|accounting.close|accounting.export",
      },
      {
        to: "/finanzen/foerderprojekte",
        label: "Förderprojekte",
        perm: "accounting.read|accounting.write|accounting.finalize|accounting.close|accounting.export|accounting.master_data",
      },
      // 0.7.6: Budgets und Export für die Steuerberatung (V-A-03)
      {
        to: "/finanzen/budgets",
        label: "Budgets",
        perm: "accounting.read|accounting.write|accounting.master_data|accounting.finalize|accounting.close|accounting.export",
      },
      {
        to: "/finanzen/steuerberatung",
        label: "Steuerberatung",
        perm: "accounting.read|accounting.write|accounting.master_data|accounting.finalize|accounting.close|accounting.export",
      },
      {
        to: "/finanzen/klassifikation",
        label: "Klassifikation",
        perm: "accounting.read|accounting.write|accounting.master_data",
      },
      {
        to: "/finanzen/abschluss",
        label: "Periodenabschluss",
        perm: "accounting.read|accounting.finalize|accounting.close|accounting.reopen|accounting.settings",
      },
      // 0.9.0: Datenübernahme mit Abstimmungsprotokoll (V-I-06, AT-15)
      {
        to: "/datenuebernahme",
        label: "Datenübernahme",
        perm: "migration.reconcile",
        match: (p) => p.startsWith("/datenuebernahme/"),
      },
    ],
  },
];

/**
 * Systembereich „sys“ in der Pflichtgliederung der VAMIREO-Vorgabe (TA §5.1).
 * Administrationsrechte umfassen keine fachlichen Rechte (TA-A04).
 */
export const SYS_NAV: NavGroup[] = [
  {
    id: "zugang",
    label: "Benutzer und Rechte",
    icon: "users",
    items: [
      {
        to: "/admin/benutzer",
        label: "Benutzer",
        perm: "system.users.read|system.users.manage",
        match: (p) => p.startsWith("/admin/benutzer/"),
      },
      { to: "/admin/rollen", label: "Rollen und Rechte", perm: "system.roles.read|system.roles.manage" },
    ],
  },
  {
    id: "organisation",
    label: "Organisation",
    icon: "organization",
    items: [{ to: "/admin/organisation", label: "Organisation", perm: "system.org.read|system.org.manage" }],
  },
  {
    id: "anbindungen",
    label: "Anbindungen",
    icon: "intake",
    items: [
      { to: "/admin/ldap", label: "Verzeichnisdienst (LDAP)", perm: "system.ldap.read|system.ldap.manage" },
      { to: "/admin/e-mail", label: "E-Mail-Versand", perm: "system.smtp.read|system.smtp.manage" },
      // 0.9.1: Banken und Produkt-ID für den FinTS-Abruf (FT-1, FT-2, FT-8: Recht der Systemeinstellungen)
      {
        to: "/admin/bankanbindung",
        label: "Bankanbindung",
        perm: "system.settings.read|system.settings.manage",
      },
      {
        to: "/admin/e-mail/protokoll",
        label: "Versandprotokoll",
        perm: "system.smtp.read|system.smtp.manage",
      },
      {
        to: "/admin/vorlagen",
        label: "E-Mail-Vorlagen",
        perm: "config.templates.read|config.templates.manage",
      },
    ],
  },
  {
    // Anwendungseigene Verwaltungsseiten zwischen „Anbindungen“ und „System“ (TA §5.1)
    id: "vereinseinstellungen",
    label: "Vereinseinstellungen",
    icon: "verein",
    items: [
      {
        to: "/admin/verein",
        label: "Nummern und Zusatzfelder",
        perm: "system.association.read|system.association.manage",
      },
      { to: "/admin/portal", label: "Mitgliederportal", perm: "system.portal.read|system.portal.manage" },
    ],
  },
  {
    id: "system",
    label: "System",
    icon: "system",
    items: [
      {
        to: "/admin/einstellungen",
        label: "Einstellungen",
        perm: "system.settings.read|system.settings.manage",
      },
      { to: "/admin/protokoll", label: "Audit-Protokoll", perm: "audit.read" },
      { to: "/admin/system", label: "Systeminformationen", perm: "system.info.read" },
    ],
  },
];

/** Info-Gruppe im Systembereich: für alle angemeldeten Personen sichtbar (keine Rechte nötig). */
export const INFO_NAV: NavGroup = {
  id: "info",
  label: "Info",
  icon: "info",
  items: [
    { to: "/admin/software-info", label: "Software-Info" },
    { to: "/admin/handbuch", label: "Handbuch", match: (p) => p.startsWith("/admin/handbuch/") },
  ],
};
SYS_NAV.push(INFO_NAV);

/** Verwaltungseinträge des Systembereichs als flache Liste (Startseite; ohne die Info-Gruppe). */
export const ADMIN_NAV: NavItem[] = SYS_NAV.filter((g) => g !== INFO_NAV).flatMap((g) => g.items);

export function visibleEntries(entries: NavEntry[], can: (perm: string) => boolean): NavEntry[] {
  return entries
    .map((e) => (isGroup(e) ? { ...e, items: e.items.filter((i) => !i.perm || can(i.perm)) } : e))
    .filter((e) => (isGroup(e) ? e.items.length > 0 : !e.perm || can(e.perm)));
}

/** `path` enthält ggf. die Suchparameter; Einträge mit Parametern gelten nur bei genau diesen. */
export function isActive(item: NavItem, path: string): boolean {
  const [pathname = ""] = path.split("?");
  if (item.to.includes("?")) return path === item.to;
  return pathname === item.to || (item.match?.(pathname) ?? false);
}
