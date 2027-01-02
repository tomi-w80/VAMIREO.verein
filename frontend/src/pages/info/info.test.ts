import { describe, expect, it } from "vitest";
import { APP_VERSION, DOCS, projectStatus, releases } from "./docs";
import { headings, slug } from "./Markdown";
import { handbookImage, imageRefs } from "./images";
import { highlight, search, sections } from "./search";

describe("Software-Info", () => {
  it("liest Version, Projektstatus und Changelog aus dem Repository", () => {
    expect(APP_VERSION).toMatch(/^\d+\.\d+\.\d+$/);
    expect(projectStatus()).toContain("nicht produktionsbereit");
    const list = releases();
    expect(list[0]?.version).toBe(APP_VERSION);
    expect(list.some((r) => r.version === "0.1.0")).toBe(true);
    expect(list.every((r) => r.body.length > 0)).toBe(true);
  });
});

describe("Handbuch", () => {
  it("erzeugt stabile Anker und ein Inhaltsverzeichnis", () => {
    expect(slug("4.2 Bewerbungsliste")).toBe("4-2-bewerbungsliste");
    expect(slug("Übersicht für Fachbereiche")).toBe("uebersicht-fuer-fachbereiche");
    const toc = headings("# Titel\n## 1. Start\n```\n## kein Titel\n```\n### 1.1 `Code` und *mehr*\n");
    expect(toc).toEqual([
      { level: 2, text: "1. Start", id: "1-start" },
      { level: 3, text: "1.1 Code und mehr", id: "1-1-code-und-mehr" },
    ]);
  });
});

describe("Handbuchsuche", () => {
  const doc = [
    "# Titel",
    "Vorwort ohne Abschnitt.",
    "## 1. Anmeldung",
    "Mit **Windows-Anmeldung** ohne Passwort; siehe [Abschnitt](#x).",
    "```",
    "## keine Überschrift im Code",
    "```",
    "### 1.1 Zwei-Faktor",
    "| Feld | Wert |",
    "|---|---|",
    "| Pflicht | immer an |",
    "## 2. Löschsperre",
    "Eine Löschsperre verhindert die Löschung. Löschsperre erneut.",
  ].join("\n");

  it("zerlegt in Abschnitte und entfernt Auszeichnung", () => {
    const list = sections(doc);
    expect(list.map((s) => s.id)).toEqual(["1-anmeldung", "1-1-zwei-faktor", "2-loeschsperre"]);
    expect(list[0]?.text).toContain("Mit Windows-Anmeldung ohne Passwort; siehe Abschnitt.");
    expect(list[0]?.text).toContain("keine Überschrift im Code");
    expect(list[1]?.text).toBe("Feld Wert Pflicht immer an");
  });

  it("findet alle Wörter unabhängig von der Schreibweise, Titeltreffer zuerst", () => {
    const list = sections(doc);
    expect(search(list, "x")).toEqual([]);
    expect(search(list, "LÖSCHSPERRE")[0]?.section.id).toBe("2-loeschsperre");
    expect(search(list, "löschsperre")[0]?.count).toBe(3);
    expect(search(list, "windows passwort").map((h) => h.section.id)).toEqual(["1-anmeldung"]);
    expect(search(list, "windows faktor")).toEqual([]);
    const hit = search(list, "immer")[0];
    expect(hit?.section.id).toBe("1-1-zwei-faktor");
    expect(hit?.snippet).toContain("immer an");
  });

  it("hebt Treffer hervor, ohne Sonderzeichen als Muster zu deuten", () => {
    expect(highlight("Eine Löschsperre, eine löschsperre.", "löschsperre")).toEqual([
      { text: "Eine ", match: false },
      { text: "Löschsperre", match: true },
      { text: ", eine ", match: false },
      { text: "löschsperre", match: true },
      { text: ".", match: false },
    ]);
    expect(highlight("a (b) c", "(b)")).toEqual([
      { text: "a ", match: false },
      { text: "(b)", match: true },
      { text: " c", match: false },
    ]);
  });
});

describe("Bildschirmfotos im Handbuch (0.9.4, TA-H08)", () => {
  it("jeder Bildverweis zeigt auf eine Datei in docs/bilder", () => {
    const refs = [...imageRefs(DOCS.userHandbook), ...imageRefs(DOCS.adminHandbook)];
    for (const ref of refs) expect(handbookImage(ref), ref).toBeTruthy();
  });

  it("lädt keine Bilder außerhalb von docs/bilder", () => {
    expect(handbookImage("https://example.org/bild.png")).toBeUndefined();
    expect(handbookImage("bilder/gibt-es-nicht.png")).toBeUndefined();
    expect(imageRefs("Text ![Alt](bilder/a.png) und ![B](bilder/b.png)")).toEqual([
      "bilder/a.png",
      "bilder/b.png",
    ]);
  });
});
