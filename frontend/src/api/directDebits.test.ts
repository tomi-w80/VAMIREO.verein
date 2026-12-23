import { describe, expect, it } from "vitest";
import { BATCH_BADGE, ITEM_BADGE, sumAmounts } from "./directDebits";

describe("Lastschrift (0.4.2)", () => {
  it("summiert Beträge ohne Gleitkomma-Rundung", () => {
    expect(sumAmounts([])).toBe("0.00");
    expect(sumAmounts(["0.10", "0.20"])).toBe("0.30");
    expect(sumAmounts(["40.00", "15.5", "1"])).toBe("56.50");
    expect(sumAmounts(["10.00", "-12.35"])).toBe("-2.35");
  });

  it("kennzeichnet Status von Stapeln und Positionen", () => {
    expect(BATCH_BADGE.booked).toBe("badge ok");
    expect(BATCH_BADGE.cancelled).toBe("badge err");
    expect(ITEM_BADGE.returned).toBe("badge err");
    expect(ITEM_BADGE.paid).toBe("badge ok");
  });
});
