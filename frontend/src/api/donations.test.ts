import { describe, expect, it } from "vitest";
import { RECEIPT_BADGE, printPdfUrl, receiptPdfUrl, yearChoices, zuwendungState } from "./donations";

describe("Spenden und Zuwendungsbestätigungen (0.7.3)", () => {
  it("zeigt den Zustand einer Zuwendung", () => {
    expect(zuwendungState({ receipt_status: null, receipt_number: null })).toBe("offen");
    expect(zuwendungState({ receipt_status: "draft", receipt_number: null })).toBe("im Entwurf");
    expect(zuwendungState({ receipt_status: "released", receipt_number: "ZB-2027-00001" })).toBe(
      "bestätigt (ZB-2027-00001)",
    );
  });

  it("bietet das laufende und die Vorjahre an", () => {
    expect(yearChoices(2028)).toEqual([2028, 2027, 2026, 2025, 2024]);
    expect(yearChoices(2028, 2)).toEqual([2028, 2027]);
  });

  it("baut die Adressen der PDF-Dateien und kennzeichnet den Status", () => {
    expect(receiptPdfUrl("x")).toBe("/api/internal/v1/donations/receipts/x/pdf");
    expect(printPdfUrl()).toBe("/api/internal/v1/donations/print-list/pdf");
    expect(printPdfUrl(["a", "b"])).toBe("/api/internal/v1/donations/print-list/pdf?ids=a&ids=b");
    expect(RECEIPT_BADGE.cancelled).toBe("badge err");
  });
});
