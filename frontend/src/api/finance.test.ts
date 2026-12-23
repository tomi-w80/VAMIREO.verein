import { describe, expect, it } from "vitest";
import {
  IMPORT_ACTION_LABELS,
  importActionBadge,
  minAmount,
  paymentBadge,
  paymentLabel,
  signedAmount,
} from "./finance";

describe("Kassenbuch (0.4.0)", () => {
  it("setzt das Vorzeichen aus der Richtung", () => {
    expect(signedAmount("in", "12.50")).toBe("12.50");
    expect(signedAmount("out", "12.50")).toBe("-12.50");
    expect(signedAmount("out", "-12.50")).toBe("-12.50");
    expect(signedAmount("in", "+5")).toBe("5");
    expect(signedAmount("out", "")).toBe("");
  });
});

describe("offene Posten (0.4.0)", () => {
  it("wählt den kleineren Betrag ohne Gleitkommazahl", () => {
    expect(minAmount("40.00", "25.00")).toBe("25.00");
    expect(minAmount("0.10", "0.2")).toBe("0.10");
    expect(minAmount("1000.00", "999.99")).toBe("999.99");
  });
  it("kennzeichnet überfällige Posten", () => {
    expect(paymentLabel("open", true)).toBe("offen, überfällig");
    expect(paymentLabel("partial", false)).toBe("teilweise bezahlt");
    expect(paymentBadge("paid", false)).toBe("ok");
    expect(paymentBadge("open", true)).toBe("err");
    expect(paymentBadge("partial", false)).toBe("warn");
  });
});

describe("Kontoauszug-Import (0.4.1)", () => {
  it("hebt neue, unsichere und fehlerhafte Zeilen unterschiedlich hervor", () => {
    expect(importActionBadge("new")).toBe("badge ok");
    expect(importActionBadge("possible_duplicate")).toBe("badge warn");
    expect(importActionBadge("outside")).toBe("badge warn");
    expect(importActionBadge("error")).toBe("badge err");
    expect(importActionBadge("duplicate")).toBe("badge");
    expect(importActionBadge("pending")).toBe("badge");
  });
  it("benennt jedes Ergebnis der Prüfung auf Deutsch", () => {
    expect(Object.keys(IMPORT_ACTION_LABELS).sort()).toEqual(
      ["duplicate", "error", "new", "outside", "pending", "possible_duplicate"].sort(),
    );
    expect(IMPORT_ACTION_LABELS.pending).toBe("Vormerkung");
  });
});
