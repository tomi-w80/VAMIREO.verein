import { describe, expect, it } from "vitest";
import { formatDate, formatDateTime } from "./format";

describe("Zeitdarstellung in Europe/Berlin", () => {
  it("rechnet Sommer- und Winterzeit korrekt um", () => {
    expect(formatDateTime("2026-07-01T10:00:00Z")).toContain("12:00");
    expect(formatDateTime("2026-12-01T10:00:00Z")).toContain("11:00");
  });
  it("zeigt reine Datumswerte ohne Tagesverschiebung", () => {
    expect(formatDate("2026-03-29")).toBe("29.03.2026");
  });
  it("zeigt einen Strich für fehlende Werte", () => {
    expect(formatDateTime(null)).toBe("–");
  });
});
