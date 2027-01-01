import { describe, expect, it } from "vitest";
import appSource from "../../App.tsx?raw";
import { DOCS } from "../../pages/info/docs";
import { sections } from "../../pages/info/search";
import { HELP, helpFor, helpPath } from "./help";

const ids = {
  user: new Set(sections(DOCS.userHandbook).map((s) => s.id)),
  admin: new Set(sections(DOCS.adminHandbook).map((s) => s.id)),
};

describe("Hilfe-Verweise (TA-H07, NB-4)", () => {
  it("jeder Verweis zeigt auf einen vorhandenen Abschnitt des Handbuchs", () => {
    const missing = HELP.filter(([, t]) => !ids[t.book].has(t.section)).map(
      ([p, t]) => `${p} → ${t.section}`,
    );
    expect(missing).toEqual([]);
  });

  it("jede Seite der Anwendung hat einen Verweis (außer dem Handbuch selbst)", () => {
    const routes = [...appSource.matchAll(/path="([^"]+)"/g)]
      .map((m) => m[1] ?? "")
      .filter((p) => p !== "*" && !p.startsWith("admin/handbuch"));
    const paths = ["/", ...routes.map((p) => "/" + p.replace(/:[a-z]+\??/gi, "beispiel"))];
    expect(paths.filter((p) => helpFor(p) === null)).toEqual([]);
  });

  it("feste Pfade gehen vor Platzhaltern; Handbuchlinks mit Sprungmarke", () => {
    expect(helpFor("/mitglieder/statistik")?.section).toBe("6-9-mitgliederstatistik-ab-0-7-0");
    expect(helpFor("/mitglieder/0190-abc")?.section).toBe("6-2-mitgliedsmaske");
    expect(helpFor("/mitglieder/")?.section).toBe("6-1-liste");
    expect(helpFor("/admin/handbuch")).toBeNull();
    expect(helpPath({ book: "admin", section: "2-benutzer" })).toBe(
      "/admin/handbuch/administration#2-benutzer",
    );
    expect(helpPath({ book: "user", section: "6-1-liste" })).toBe("/admin/handbuch#6-1-liste");
  });
});
