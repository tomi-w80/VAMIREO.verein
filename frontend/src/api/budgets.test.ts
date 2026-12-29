import { describe, expect, it } from "vitest";
import { budgetYears, mappingChanges, validTaxAccount, type TaxMapping } from "./budgets";

describe("Budgets und Steuerberatung (0.7.6)", () => {
  it("prüft Kontonummern: leer oder 1 bis 8 Ziffern", () => {
    expect(validTaxAccount("")).toBe(true);
    expect(validTaxAccount(" 4930 ")).toBe(true);
    expect(validTaxAccount("12345678")).toBe(true);
    expect(validTaxAccount("123456789")).toBe(false);
    expect(validTaxAccount("48A")).toBe(false);
  });

  it("bietet Geschäftsjahre von 10 zurück bis 5 voraus", () => {
    const years = budgetYears(2027);
    expect(years[0]).toBe(2032);
    expect(years.at(-1)).toBe(2017);
    expect(years).toHaveLength(16);
  });

  it("sendet nur geänderte Kontonummern", () => {
    const mapping: TaxMapping = {
      types: [
        {
          id: "t1",
          code: "A",
          name: "A",
          category: "K",
          direction: "expense",
          active: true,
          tax_account: "4930",
          version: 2,
        },
        {
          id: "t2",
          code: "B",
          name: "B",
          category: "K",
          direction: "expense",
          active: true,
          tax_account: null,
          version: 1,
        },
      ],
      accounts: [
        {
          id: "a1",
          short_code: "KASSE",
          name: "Kasse",
          kind: "cash",
          active: true,
          tax_account: null,
          version: 3,
        },
      ],
    };
    expect(mappingChanges(mapping, { "type:t1": "4930", "type:t2": " ", "account:a1": "1000" })).toEqual([
      { kind: "account", id: "a1", tax_account: "1000", version: 3 },
    ]);
    expect(mappingChanges(mapping, { "type:t1": "" })).toEqual([
      { kind: "type", id: "t1", tax_account: null, version: 2 },
    ]);
  });
});
