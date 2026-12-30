import { describe, expect, it } from "vitest";
import {
  formatValue,
  fromApi,
  groupRows,
  inputValue,
  isFiscalYearStart,
  parseValue,
  reasonMissing,
  rowState,
  toApi,
} from "./migration";

describe("Datenübernahme", () => {
  it("liest Anzahlen und Beträge ohne Gleitkommazahl", () => {
    expect(parseValue("", "count")).toBeNull();
    expect(parseValue("1.234", "count")).toBe(1234);
    expect(parseValue("12,5", "count")).toBeUndefined();
    expect(parseValue("-3", "count")).toBeUndefined();
    expect(parseValue("1.234,56", "amount")).toBe(123456);
    expect(parseValue("-12,5", "amount")).toBe(-1250);
    expect(parseValue("12,345", "amount")).toBeUndefined();
    expect(toApi(123456, "amount")).toBe("1234.56");
    expect(toApi(-5, "amount")).toBe("-0.05");
    expect(toApi(42, "count")).toBe("42");
    expect(fromApi("72.00", "amount")).toBe(7200);
    expect(fromApi("5", "count")).toBe(5);
    expect(inputValue("35.50", "amount")).toBe("35,50");
    expect(inputValue(null, "count")).toBe("");
  });

  it("berechnet Ergebnis und Abweichung wie der Server", () => {
    expect(rowState(500, 500)).toEqual({ status: "match", difference: 0 });
    expect(rowState(500, 498)).toEqual({ status: "deviation", difference: -2 });
    expect(rowState(500, null)).toEqual({ status: "missing", difference: null });
    expect(reasonMissing("match", "", 10)).toBe(false);
    expect(reasonMissing("deviation", "zu kurz", 10)).toBe(true);
    expect(reasonMissing("missing", "In WISO nicht vorhanden", 10)).toBe(false);
  });

  it("zeigt Werte deutsch an und gruppiert in Serverreihenfolge", () => {
    expect(formatValue(123456, "amount")).toBe("1.234,56\u00a0€");
    expect(formatValue(3, "count", true)).toBe("+3");
    expect(formatValue(null, "count")).toBe("–");
    const g = groupRows([
      { group: "A", k: 1 },
      { group: "B", k: 2 },
      { group: "A", k: 3 },
    ]);
    expect(g.map(([n, r]) => [n, r.length])).toEqual([
      ["A", 2],
      ["B", 1],
    ]);
  });

  it("erkennt den Geschäftsjahresbeginn", () => {
    expect(isFiscalYearStart("2027-01-01", 1)).toBe(true);
    expect(isFiscalYearStart("2027-07-01", 1)).toBe(false);
    expect(isFiscalYearStart("2027-07-01", 7)).toBe(true);
    expect(isFiscalYearStart("2027-01-02", 1)).toBe(false);
  });
});
