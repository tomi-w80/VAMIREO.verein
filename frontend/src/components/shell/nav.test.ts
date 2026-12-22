import { describe, expect, it } from "vitest";
import appSource from "../../App.tsx?raw";
import { holds } from "../../auth/AuthContext";
import { INFO_NAV, SYS_NAV, WORK_NAV, isActive, isGroup, visibleEntries } from "./nav";

describe("isActive", () => {
  const list = {
    to: "/admin/benutzer",
    label: "Benutzer",
    match: (p: string) => p.startsWith("/admin/benutzer/"),
  };
  const withQuery = { to: "/admin/protokoll?typ=login", label: "Anmeldungen" };
  it("berücksichtigt Detailseiten und Suchparameter", () => {
    expect(isActive(list, "/admin/benutzer")).toBe(true);
    expect(isActive(list, "/admin/benutzer/abc")).toBe(true);
    expect(isActive(list, "/admin/rollen")).toBe(false);
    expect(isActive(withQuery, "/admin/protokoll")).toBe(false);
    expect(isActive(withQuery, "/admin/protokoll?typ=login")).toBe(true);
  });
});

describe("Rechnungen (0.3.1, 0.3.3)", () => {
  const entry = (perms: string[]) =>
    visibleEntries(WORK_NAV, (p) => holds(new Set(perms), p))
      .flatMap((e) => (isGroup(e) ? e.items : [e]))
      .some((i) => i.to === "/abrechnung");
  it("erscheinen mit Vorbereitungs-, Freigabe- oder Stornorecht, sonst nicht", () => {
    expect(entry(["billing.prepare"])).toBe(true);
    expect(entry(["billing.approve"])).toBe(true);
    expect(entry(["invoices.cancel"])).toBe(true);
    expect(entry(["invoices.send"])).toBe(true);
    expect(entry(["contributions.read", "contributions.write"])).toBe(false);
    expect(entry([])).toBe(false);
  });
});

describe("Druckliste (0.3.4, B-13)", () => {
  const entry = (perms: string[]) =>
    visibleEntries(WORK_NAV, (p) => holds(new Set(perms), p))
      .flatMap((e) => (isGroup(e) ? e.items : [e]))
      .some((i) => i.to === "/abrechnung/druckliste");
  it("erscheint nur mit dem Versandrecht", () => {
    expect(entry(["invoices.send"])).toBe(true);
    expect(entry(["billing.prepare", "billing.approve", "invoices.cancel"])).toBe(false);
  });
});

describe("Abrechnungseinstellungen (B-11)", () => {
  const entry = (perms: string[]) =>
    visibleEntries(WORK_NAV, (p) => holds(new Set(perms), p))
      .flatMap((e) => (isGroup(e) ? e.items : [e]))
      .some((i) => i.to === "/abrechnung/einstellungen");
  it("erscheinen nur mit eigenem Recht, nicht mit Vorbereiten oder Freigeben", () => {
    expect(entry(["billing.settings"])).toBe(true);
    expect(entry(["billing.prepare", "billing.approve"])).toBe(false);
    expect(entry(["system.users.manage", "system.roles.manage"])).toBe(false);
  });
});

describe("Navigation", () => {
  it("folgt der Pflichtgliederung des Sys-Bereichs (TA §5.1)", () => {
    expect(SYS_NAV.map((g) => g.label)).toEqual([
      "Benutzer und Rechte",
      "Organisation",
      "Anbindungen",
      "Vereinseinstellungen",
      "System",
      "Info",
    ]);
  });
  it("verlangt für jeden Sys-Punkt außer Info ein Recht (TA-N06)", () => {
    for (const g of SYS_NAV.filter((g) => g !== INFO_NAV))
      for (const i of g.items) expect(i.perm).toBeTruthy();
  });
  it("zeigt ohne Rechte nur Info und Übersicht (TA-N03, TA-S01)", () => {
    const none = () => false;
    expect(visibleEntries(SYS_NAV, none).map((e) => (isGroup(e) ? e.id : e.to))).toEqual(["info"]);
    expect(visibleEntries(WORK_NAV, none)).toHaveLength(1);
  });
});

describe("Navigation und Seiten (TA-N06)", () => {
  // Routen werden aus dem Quelltext gelesen: Pfad und das Recht des umschließenden Guard
  const routes = new Map<string, string | null>();
  for (const m of appSource.matchAll(/path="([^"]+)"\s*element=\{\s*(?:<Guard perm="([^"]+)">)?/g))
    routes.set(`/${m[1]}`, m[2] ?? null);
  const items = [
    ...SYS_NAV.flatMap((g) => g.items),
    ...WORK_NAV.flatMap((e) => (isGroup(e) ? e.items : [e])),
  ];
  it("jeder Menüpunkt hat eine Seite mit derselben Rechteprüfung", () => {
    for (const i of items) {
      if (i.to === "/") continue;
      const path = i.to.split("?")[0]!;
      const key = routes.has(path) ? path : `${path}/:book?`;
      expect(routes.has(key), `Seite für ${path}`).toBe(true);
      expect(routes.get(key) ?? undefined, `Recht für ${path}`).toBe(i.perm);
    }
  });
  it("jede Verwaltungsseite prüft ein Recht", () => {
    const open = new Set([
      "/*",
      "/konto",
      "/benachrichtigungen",
      "/admin/software-info",
      "/admin/handbuch/:book?",
    ]);
    for (const [path, perm] of routes) if (!open.has(path)) expect(perm, path).toBeTruthy();
  });
});

describe("Sys-Seiten: Ansehen und Ändern getrennt (TA-S02, OE-12)", () => {
  const items = (perms: string[]) =>
    visibleEntries(SYS_NAV, (p) => holds(new Set(perms), p))
      .flatMap((e) => (isGroup(e) ? e.items : [e]))
      .map((i) => i.to);
  it("zeigt die Seite mit dem Recht zum Ansehen", () => {
    expect(items(["system.org.read"])).toContain("/admin/organisation");
    expect(items(["system.smtp.read"])).toEqual(
      expect.arrayContaining(["/admin/e-mail", "/admin/e-mail/protokoll"]),
    );
    expect(items(["config.templates.read"])).toContain("/admin/vorlagen");
  });
  it("zeigt die Seite auch mit dem Recht zum Ändern", () => {
    expect(items(["system.users.manage"])).toContain("/admin/benutzer");
  });
  it("zeigt fremde Seiten nicht", () => {
    expect(items(["system.org.read"])).not.toContain("/admin/benutzer");
  });
});
