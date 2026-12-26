import { describe, expect, it } from "vitest";
import { isEmptySums, monthLabel, periodRange, reportParams } from "./reports";

describe("Auswertungen", () => {
  it("bildet Tag, Kalendermonat und freien Zeitraum (AT-09)", () => {
    expect(periodRange("day", "2027-01-20", "", "", "")).toEqual(["2027-01-20", "2027-01-20"]);
    expect(periodRange("month", "", "2027-02", "", "")).toEqual(["2027-02-01", "2027-02-28"]);
    expect(periodRange("month", "", "2028-02", "", "")).toEqual(["2028-02-01", "2028-02-29"]);
    expect(periodRange("month", "", "2027-12", "", "")).toEqual(["2027-12-01", "2027-12-31"]);
    expect(periodRange("range", "", "", "2027-01-01", "2027-03-31")).toEqual(["2027-01-01", "2027-03-31"]);
    expect(periodRange("range", "", "", "2027-03-01", "2027-01-01")).toBeNull();
    expect(periodRange("day", "", "", "", "")).toBeNull();
    expect(periodRange("month", "", "27-1", "", "")).toBeNull();
  });

  it("lässt leere Filter weg", () => {
    const p = reportParams({ date_from: "2027-01-01", account_id: "", direction: null, status: "finalized" });
    expect(p.toString()).toBe("date_from=2027-01-01&status=finalized");
  });

  it("formatiert Monate und erkennt leere Summen", () => {
    expect(monthLabel("2027-01-01")).toBe("01/27");
    expect(isEmptySums(null)).toBe(true);
    expect(isEmptySums({ income: "0.00", expense: "0.00", balance: "0.00", count: 0 })).toBe(true);
    expect(isEmptySums({ income: "0.00", expense: "5.00", balance: "-5.00", count: 1 })).toBe(false);
  });
});
