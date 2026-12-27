import { describe, expect, it } from "vitest";
import { ageOn, euro, paragraphs, stateBadge, tokenFromHash } from "./portal";

describe("Portal", () => {
  it("teilt Texte an Leerzeilen in Absätze", () => {
    expect(paragraphs("Willkommen.\n\n  \nZweiter Absatz\nmit Umbruch.\n")).toEqual([
      "Willkommen.",
      "Zweiter Absatz\nmit Umbruch.",
    ]);
    expect(paragraphs("   ")).toEqual([]);
  });

  it("kennzeichnet gültige und künftige Fassungen", () => {
    expect(stateBadge("gilt heute")).toBe("badge ok");
    expect(stateBadge("gilt künftig")).toBe("badge warn");
    expect(stateBadge("abgelöst")).toBe("badge");
    expect(stateBadge("zurückgezogen")).toBe("badge");
  });

  it("berechnet das Alter am Stichtag (Minderjährige, W-6)", () => {
    expect(ageOn("2010-03-01", "2027-02-28")).toBe(16);
    expect(ageOn("2010-03-01", "2027-03-01")).toBe(17);
    expect(ageOn("2009-01-01", "2027-01-01")).toBe(18);
    expect(ageOn("", "2027-01-01")).toBeNull();
  });

  it("liest das Token nur aus dem Fragment des Links", () => {
    expect(tokenFromHash("#t=abc_DEF-123")).toBe("abc_DEF-123");
    expect(tokenFromHash("#x=1&t=zz")).toBe("zz");
    expect(tokenFromHash("")).toBeNull();
    expect(tokenFromHash("#t=<script>")).toBeNull();
  });

  it("formatiert Beiträge in Euro", () => {
    expect(euro("40.00")).toMatch(/^40,00\s€$/);
    expect(euro("x")).toBe("x");
  });
});
