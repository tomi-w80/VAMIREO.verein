/**
 * TA-F02: Schrift auf der Navigationsfarbe mindestens 4,5 : 1, Symbole, Fokusrahmen und Markierung
 * der aktiven Seite mindestens 3 : 1 – im hellen und im dunklen Modus.
 */
import { describe, expect, it } from "vitest";
import css from "./tokens.css?raw";

function block(selector: string): Record<string, string> {
  const start = css.indexOf(`${selector} {`);
  if (start < 0) throw new Error(`Block ${selector} fehlt`);
  const body = css.slice(start, css.indexOf("\n}", start));
  const vars: Record<string, string> = {};
  for (const m of body.matchAll(/(--[\w-]+):\s*(#[0-9a-fA-F]{6})\s*;/g)) vars[m[1]!] = m[2]!;
  return vars;
}

function luminance(hex: string): number {
  const c = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255);
  const [r, g, b] = c.map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4)) as [
    number,
    number,
    number,
  ];
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function contrast(a: string, b: string): number {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x) as [number, number];
  return (hi + 0.05) / (lo + 0.05);
}

const light = block(":root");
const palettes = { hell: light, dunkel: { ...light, ...block(':root[data-theme="dark"]') } };
const backgrounds = ["--shell-nav", "--shell-nav-hover", "--shell-nav-active", "--shell-tab-active"];

describe("Kontrast der Navigationsfarbe (TA-F02)", () => {
  it("berechnet Kontraste wie WCAG", () => {
    expect(contrast("#ffffff", "#000000")).toBeCloseTo(21, 5);
    expect(contrast("#777777", "#ffffff")).toBeCloseTo(4.48, 2);
  });
  for (const [name, p] of Object.entries(palettes)) {
    describe(name, () => {
      for (const bg of backgrounds) {
        it(`Schrift auf ${bg} ≥ 4,5 : 1`, () => {
          expect(contrast(p["--shell-text"]!, p[bg]!)).toBeGreaterThanOrEqual(4.5);
        });
        it(`Markierung/Fokus (Akzent) auf ${bg} ≥ 3 : 1`, () => {
          expect(contrast(p["--shell-accent"]!, p[bg]!)).toBeGreaterThanOrEqual(3);
        });
      }
      it("gedämpfte Schrift auf der Navigation ≥ 4,5 : 1", () => {
        expect(contrast(p["--shell-muted"]!, p["--shell-nav"]!)).toBeGreaterThanOrEqual(4.5);
      });
      it("Kopfzeile: Organisationsname ≥ 4,5 : 1", () => {
        expect(contrast(p["--shell-org"]!, p["--shell-head"]!)).toBeGreaterThanOrEqual(4.5);
      });
      it("Zähler und Initialen ≥ 4,5 : 1", () => {
        expect(contrast(p["--badge-fg"]!, p["--badge-bg"]!)).toBeGreaterThanOrEqual(4.5);
        expect(contrast(p["--avatar-fg"]!, p["--avatar-bg"]!)).toBeGreaterThanOrEqual(4.5);
      });
    });
  }
});
