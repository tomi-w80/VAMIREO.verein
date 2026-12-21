import { describe, expect, it } from "vitest";
import { euroInput, formatEuro, parseEuro } from "./contributions";

describe("Beträge", () => {
  it("zeigt Serverbeträge ohne Gleitkommarundung an", () => {
    expect(formatEuro("40.00")).toBe("40,00 €");
    expect(formatEuro("1234567.5")).toBe("1.234.567,50 €");
    expect(formatEuro("0.10")).toBe("0,10 €");
    expect(formatEuro(null)).toBe("–");
  });
  it("wandelt deutsche Eingaben ins Serverformat", () => {
    expect(parseEuro("12,50")).toBe("12.50");
    expect(parseEuro("1.234,50 €")).toBe("1234.50");
    expect(parseEuro("18")).toBe("18");
    expect(euroInput("7.50")).toBe("7,50");
  });
});
