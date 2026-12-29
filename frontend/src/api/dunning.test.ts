import { describe, expect, it } from "vitest";
import { LETTER_BADGE, printPdfUrl, renderSample, unknownPlaceholders } from "./dunning";

describe("Mahnwesen (0.7.1)", () => {
  const known = { name: "Name", summe: "Summe", frist: "Frist" };

  it("erkennt unbekannte Platzhalter wie das Backend", () => {
    expect(unknownPlaceholders("Hallo {name}, bitte {summe} bis {frist}.", known)).toEqual([]);
    expect(unknownPlaceholders("{iban} und {iban} und {}", known)).toEqual(["iban", ""]);
  });

  it("füllt die Vorschau mit Beispielwerten und lässt Unbekanntes stehen", () => {
    expect(renderSample("{name}: {summe} ({x})", { name: "Erika Probe", summe: "40,00 €" })).toBe(
      "Erika Probe: 40,00 € ({x})",
    );
  });

  it("baut die Adresse des Sammel-PDF und kennzeichnet den Status", () => {
    expect(printPdfUrl()).toBe("/api/internal/v1/finance/dunning/print-list/pdf");
    expect(printPdfUrl(["a", "b"])).toBe("/api/internal/v1/finance/dunning/print-list/pdf?ids=a&ids=b");
    expect(LETTER_BADGE.released).toBe("badge ok");
  });
});
