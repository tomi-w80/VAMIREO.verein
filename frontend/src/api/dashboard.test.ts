import { describe, expect, it } from "vitest";
import { metricText, type DashboardMetric } from "./dashboard";

const base: DashboardMetric = {
  label: "x",
  count: null,
  amount: null,
  day: null,
  link: null,
  note: null,
  attention: false,
};

describe("metricText", () => {
  it("zeigt die Anzahl mit Betrag als Zusatz", () => {
    const t = metricText({ ...base, count: 3, amount: "120.50" });
    expect(t.value).toBe("3");
    expect(t.extra).toContain("120,50");
  });
  it("zeigt einen Betrag ohne Anzahl", () => {
    expect(metricText({ ...base, amount: "-8.00" }).value).toContain("8,00");
  });
  it("zeigt ein Datum oder einen Strich", () => {
    expect(metricText({ ...base, day: "2027-03-15" }).value).toContain("2027");
    expect(metricText(base).value).toBe("–");
  });
});
