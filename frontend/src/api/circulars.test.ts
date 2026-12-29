import { describe, expect, it } from "vitest";
import { filterFromSearch, filterSummary, filterToSearch, reachedCount } from "./circulars";

describe("Rundschreiben (0.7.4)", () => {
  it("übernimmt nur bekannte Filter der Mitgliederliste", () => {
    const sp = new URLSearchParams("q=Beispiel&status=active&status=future&page=3&sort=name&scope=");
    expect(filterFromSearch(sp)).toEqual({ q: ["Beispiel"], status: ["active", "future"] });
  });

  it("baut die Adresszeile für die Mitgliederliste wieder auf", () => {
    expect(filterToSearch({ q: ["Beispiel"], status: ["active", "future"] })).toBe(
      "q=Beispiel&status=active&status=future",
    );
  });

  it("beschreibt den Filter lesbar", () => {
    expect(filterSummary({ q: ["Probe"], status: ["active"] }, { active: "aktiv" })).toBe(
      "Mitglieder · Suche: Probe · Status: aktiv",
    );
    expect(filterSummary({ scope: ["all"], function_id: ["f1"] }, {}, () => "Vorstand")).toBe(
      "alle Kontakte · Funktion: Vorstand",
    );
  });

  it("kennt die Filter aus 0.7.5 (Gruppe, Haushalt, Vertretung, Ehrung)", () => {
    const sp = new URLSearchParams("group_id=g1&household=none&minor_without_guardian=true&honor_type_id=h1");
    const f = filterFromSearch(sp);
    expect(Object.keys(f).sort()).toEqual([
      "group_id",
      "honor_type_id",
      "household",
      "minor_without_guardian",
    ]);
    expect(
      filterSummary(f, {}, undefined, {
        group: () => "Abteilung Sport › Schwimmen",
        honor: () => "Ehrennadel",
      }),
    ).toBe(
      "Mitglieder · Gruppe: Abteilung Sport › Schwimmen · ohne Haushalt · minderjährig ohne Vertretung · Ehrung: Ehrennadel",
    );
  });

  it("zählt E-Mail- und Briefempfänger für die Bestätigung", () => {
    expect(reachedCount({ email_count: 3, post_count: 2 })).toBe(5);
  });
});
