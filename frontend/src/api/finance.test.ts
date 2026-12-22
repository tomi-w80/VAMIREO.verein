import { describe, expect, it } from "vitest";
import { minAmount, paymentBadge, paymentLabel, signedAmount } from "./finance";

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
