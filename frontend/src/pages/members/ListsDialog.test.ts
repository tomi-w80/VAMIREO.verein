import { describe, expect, it } from "vitest";
import { listParams, nextMonthRange, type ListOptions } from "./ListsDialog";

const base: ListOptions = {
  kind: "address",
  format: "csv",
  sort: "postal_code",
  withPhone: true,
  withEmail: false,
  dateFrom: "2027-02-01",
  dateTo: "2027-02-28",
  hideYear: true,
  labelFormat: "70x36",
  skip: "3",
  title: " Anwesenheitsliste ",
  subtitle: "",
  onlySelected: false,
};

describe("Listen der Mitgliederliste", () => {
  it("übernimmt den Filter und nur die Optionen der gewählten Liste", () => {
    const p = listParams(base, new URLSearchParams("scope=members&status=active"), []);
    expect(p.get("scope")).toBe("members");
    expect(p.getAll("status")).toEqual(["active"]);
    expect(p.get("format")).toBe("csv");
    expect(p.get("sort")).toBe("postal_code");
    expect(p.get("with_phone")).toBe("true");
    expect(p.has("with_email")).toBe(false);
    expect(p.has("date_from")).toBe(false);
  });

  it("nutzt bei Auswahl nur die gewählten Kennungen", () => {
    const p = listParams({ ...base, onlySelected: true }, new URLSearchParams("q=Muster"), ["a", "b"]);
    expect(p.has("q")).toBe(false);
    expect(p.getAll("ids")).toEqual(["a", "b"]);
    expect(p.get("include_archived")).toBe("true");
  });

  it("Etiketten sind immer PDF, Geburtstage mit Zeitraum, Unterschriftenliste mit Überschrift", () => {
    const labels = listParams({ ...base, kind: "labels" }, new URLSearchParams(), []);
    expect([labels.get("format"), labels.get("label_format"), labels.get("skip")]).toEqual([
      "pdf",
      "70x36",
      "3",
    ]);
    const bd = listParams({ ...base, kind: "birthdays" }, new URLSearchParams(), []);
    expect([bd.get("date_from"), bd.get("date_to"), bd.get("hide_year")]).toEqual([
      "2027-02-01",
      "2027-02-28",
      "true",
    ]);
    const sig = listParams({ ...base, kind: "signatures" }, new URLSearchParams(), []);
    expect(sig.get("title")).toBe("Anwesenheitsliste");
    expect(sig.has("subtitle")).toBe(false);
  });

  it("schlägt den nächsten Kalendermonat vor", () => {
    expect(nextMonthRange(new Date(2027, 0, 31))).toEqual({ from: "2027-02-01", to: "2027-02-28" });
    expect(nextMonthRange(new Date(2027, 11, 5))).toEqual({ from: "2028-01-01", to: "2028-01-31" });
  });
});
