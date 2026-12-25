import { describe, expect, it } from "vitest";
import { docLabel, fileUrl, formatSize, uploadForm } from "./receipts";

describe("Belege", () => {
  it("zeigt Dateigrößen lesbar", () => {
    expect(formatSize(512)).toBe("512 B");
    expect(formatSize(2048)).toBe("2 KB");
    expect(formatSize(1.5 * 1024 * 1024)).toBe("1,5 MB");
  });

  it("bezeichnet Belege mit Nummer, sonst mit Dateiname", () => {
    expect(docLabel({ type_label: "Rechnung", number: "R-7", file_name: "a.pdf" })).toBe("Rechnung R-7");
    expect(
      docLabel({ type_label: "Kontoauszug", number: null, statement_number: "2/2027", file_name: "a.pdf" }),
    ).toBe("Kontoauszug 2/2027");
    expect(docLabel({ type_label: "Sonstiges", number: null, file_name: "quittung.png" })).toBe(
      "Sonstiges (quittung.png)",
    );
  });

  it("sendet nur ausgefüllte Felder", () => {
    const fd = uploadForm(new File(["x"], "beleg.pdf"), {
      doc_type: "",
      number: " R-1 ",
      split_position: null,
    });
    expect(fd.get("file")).toBeInstanceOf(File);
    expect(fd.has("doc_type")).toBe(false);
    expect(fd.has("split_position")).toBe(false);
    expect(fd.get("number")).toBe("R-1");
  });

  it("liefert Dateien nur über die Schnittstelle", () => {
    expect(fileUrl("abc")).toBe("/api/internal/v1/accounting/documents/abc/file");
    expect(fileUrl("abc", true)).toBe("/api/internal/v1/accounting/documents/abc/file?inline=true");
  });
});
