import { describe, expect, it } from "vitest";
import {
  centsToApi,
  fiscalYearRange,
  fitsDirection,
  remainingCents,
  selectable,
  splitsForApi,
  toCents,
  validOn,
  type SplitDraft,
} from "./accounting";

const draft = (amount: string): SplitDraft => ({
  key: amount, amount, category_id: "c", type_id: "t", purpose_id: "p", project_id: "", sphere: "", comment: "",
}); // prettier-ignore

describe("Buchungen mit Teilpositionen (0.5.0)", () => {
  it("rechnet Beträge in ganzen Cent ohne Gleitkommazahl", () => {
    expect(toCents("-120.00")).toBe(-12000);
    expect(toCents("29,99")).toBe(2999);
    expect(toCents("1.234,5")).toBe(123450);
    expect(toCents("0.1")).toBe(10);
    expect(toCents("12,345")).toBeNull();
    expect(toCents("abc")).toBeNull();
    expect(centsToApi(-1)).toBe("-0.01");
    expect(centsToApi(123450)).toBe("1234.50");
  });

  it("zeigt den Rest der Aufteilung (AT-07: 50 + 40 + 29,99 von 120 €)", () => {
    expect(remainingCents("-120.00", [draft("50"), draft("40"), draft("29,99")])).toBe(1);
    expect(remainingCents("-120.00", [draft("50"), draft("40"), draft("30")])).toBe(0);
    expect(remainingCents("-120.00", [draft("50"), draft("80")])).toBe(-1000);
    expect(remainingCents("-120.00", [draft("0")])).toBeNull();
  });

  it("übernimmt das Vorzeichen des Umsatzes für den Server", () => {
    const out = splitsForApi("-120.00", [draft("50"), draft("40,5")]);
    expect(out.map((s) => s.amount)).toEqual(["-50.00", "-40.50"]);
    expect(splitsForApi("30.00", [draft("30")])[0]?.amount).toBe("30.00");
    expect(out[0]?.project_id).toBeNull();
  });

  it("zeigt nur gültige, aktive Werte passender Richtung; gewählte bleiben sichtbar", () => {
    const v = (id: string, active: boolean, direction: "income" | "expense" | "both", valid_to: string | null = null) => ({
      id, code: id, name: id, sort_order: 0, active, used: false, version: 1, direction, valid_from: null, valid_to,
    }); // prettier-ignore
    const list = [
      v("a", true, "expense"),
      v("b", false, "expense"),
      v("c", true, "income"),
      v("d", true, "both", "2026-01-31"),
    ];
    const ids = (keep: string | null) =>
      selectable(list, "2026-12-15", keep, (x) => x.direction, -500).map((x) => x.id);
    expect(ids(null)).toEqual(["a"]);
    expect(ids("b")).toEqual(["a", "b"]);
    expect(fitsDirection("both", 100)).toBe(true);
    expect(validOn({ valid_from: "2027-01-01", valid_to: null }, "2026-12-15")).toBe(false);
  });
});

describe("fiscalYearRange", () => {
  it("Kalenderjahr und abweichendes Geschäftsjahr", () => {
    expect(fiscalYearRange(2027, 1)).toEqual(["2027-01-01", "2027-12-31"]);
    expect(fiscalYearRange(2026, 7)).toEqual(["2026-07-01", "2027-06-30"]);
    expect(fiscalYearRange(2027, 3)).toEqual(["2027-03-01", "2028-02-29"]);
  });
});
