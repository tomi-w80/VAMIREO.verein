import { describe, expect, it } from "vitest";
import { budgetUsedPercent, exportParams, proofState, repeatable } from "./funding";

describe("Förderprojekte (0.5.4)", () => {
  it("rechnet den Budgetanteil in ganzen Cent", () => {
    expect(budgetUsedPercent("1000.00", "330.00")).toBe(33);
    expect(budgetUsedPercent("0.30", "0.10")).toBe(33);
    expect(budgetUsedPercent("1000", "1500.00")).toBe(150);
    expect(budgetUsedPercent(null, "10.00")).toBeNull();
    expect(budgetUsedPercent("0.00", "10.00")).toBeNull();
  });

  it("beschreibt den Stand der Nachweise", () => {
    expect(proofState({ complete: true, missing_count: 0, rows: [] })[0]).toBe("Keine Positionen");
    expect(proofState({ complete: true, missing_count: 0, rows: [{}] as never })).toEqual([
      "Nachweise vollständig",
      "ok",
    ]);
    expect(proofState({ complete: false, missing_count: 1, rows: [{}] as never })[0]).toBe(
      "1 Nachweis fehlt",
    );
    expect(proofState({ complete: false, missing_count: 3, rows: [{}] as never })[0]).toBe(
      "3 Nachweise fehlen",
    );
  });

  it("wiederholbar nur bei abgeschlossenem Zeitraum und festgeschriebenen Positionen", () => {
    expect(repeatable({ period_closed: true, not_finalized: 0 })).toBe(true);
    expect(repeatable({ period_closed: false, not_finalized: 0 })).toBe(false);
    expect(repeatable({ period_closed: true, not_finalized: 2 })).toBe(false);
  });

  it("setzt geschwärzte Kopien nur für das ZIP-Paket", () => {
    expect(exportParams("2027-01-01", "2027-03-14", "zip", true).toString()).toBe(
      "date_from=2027-01-01&date_to=2027-03-14&format=zip&redacted=true",
    );
    expect(exportParams("2027-01-01", "2027-03-14", "pdf", true).get("redacted")).toBeNull();
  });
});
