import { describe, expect, it } from "vitest";
import { ageOn, parseYears } from "./Relations";

describe("Gruppen, Vertretung und Jubiläen (0.7.5)", () => {
  it("rechnet das Alter in vollen Jahren", () => {
    expect(ageOn("2009-12-30", "2027-12-29")).toBe(17);
    expect(ageOn("2009-12-29", "2027-12-29")).toBe(18);
    expect(ageOn("2008-02-29", "2026-02-28")).toBe(17);
  });

  it("liest Jubiläumsjahre aus dem Textfeld", () => {
    expect(parseYears("10, 25,40 ; 50 60")).toEqual([10, 25, 40, 50, 60]);
    expect(parseYears("25, 10, 25")).toEqual([10, 25]);
    expect(parseYears("")).toBeNull();
    expect(parseYears("10, 0")).toBeNull();
    expect(parseYears("10, zehn")).toBeNull();
    expect(parseYears("101")).toBeNull();
  });
});
