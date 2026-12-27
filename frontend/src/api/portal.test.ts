import { describe, expect, it } from "vitest";
import { paragraphs, stateBadge } from "./portal";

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
});
