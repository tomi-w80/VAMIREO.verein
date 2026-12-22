import { describe, expect, it } from "vitest";
import { centsToAmount, previewTotals, rateLabel, toCents, toMilli } from "./revenues";

describe("Erlöse: Vorschau der Berechnung (0.3.5)", () => {
  it("rechnet wie der Server: Position gerundet, Steuer je Satz einmal gerundet", () => {
    const t = previewTotals([
      { quantity: "3", unitPrice: "10.00", category: "S", rate: "19.00", note: null },
      { quantity: "1", unitPrice: "12.34", category: "S", rate: "19.00", note: null },
      { quantity: "1", unitPrice: "9.99", category: "S", rate: "7.00", note: null },
      { quantity: "1", unitPrice: "50,00", category: "E", rate: "0.00", note: "Steuerfrei" },
    ])!;
    expect(t.groups.map((g) => [g.rate, g.net, g.tax])).toEqual([
      ["19.00", 4234, 804],
      ["7.00", 999, 70],
      ["0.00", 5000, 0],
    ]);
    expect(centsToAmount(t.net + t.tax)).toBe("111.07");
  });

  it("rundet Mengen mit Nachkommastellen kaufmännisch", () => {
    const t = previewTotals([
      { quantity: "1,5", unitPrice: "33.33", category: "S", rate: "19.00", note: null },
    ])!;
    expect(t.net).toBe(5000);
  });

  it("lehnt ungültige Eingaben ab", () => {
    expect(toCents("1.234")).toBeNull();
    expect(toCents("-1")).toBeNull();
    expect(toMilli("0,0001")).toBeNull();
    expect(
      previewTotals([{ quantity: "0", unitPrice: "1", category: "S", rate: "19", note: null }]),
    ).toBeNull();
  });

  it("zeigt Steuersätze deutsch", () => {
    expect(rateLabel("19.00")).toBe("19 %");
    expect(rateLabel("5.50")).toBe("5,5 %");
  });
});
