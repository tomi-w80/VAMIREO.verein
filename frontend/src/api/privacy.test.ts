import { describe, expect, it } from "vitest";
import { caseLabel, defaultDeferUntil, resultText } from "./privacy";

describe("Löschliste (0.5.5)", () => {
  it("beschreibt den Umfang einer Ausführung ohne leere Angaben", () => {
    expect(resultText({ contacts: 1, fields: 7, bank_accounts: 2, mandates_revoked: 0 })).toBe(
      "1 Person anonymisiert, 7 Angaben geleert, 2 Bankverbindungen gelöscht",
    );
    expect(resultText({})).toBe("");
  });

  it("bezeichnet Personen und Bankverbindungen", () => {
    const person = {
      contact_name: "Probe, Erika",
      contact_number: "9.010",
      kind: "contact" as const,
      iban_masked: null,
    };
    expect(caseLabel(person)).toBe("Probe, Erika (Nr. 9.010)");
    expect(caseLabel({ ...person, kind: "bank_account", iban_masked: "DE89 **** 3000" })).toBe(
      "Probe, Erika (Nr. 9.010) – DE89 **** 3000",
    );
    expect(caseLabel({ ...person, contact_number: null, kind: "bank_account" })).toBe(
      "Probe, Erika – Bankdaten gelöscht",
    );
  });

  it("bezeichnet Anträge aus dem Mitgliederportal (0.6.2)", () => {
    const base = { contact_name: "Probe, Erika", contact_number: null, iban_masked: null };
    expect(caseLabel({ ...base, kind: "application", reference: "A-ABCD2345" })).toBe(
      "Antrag A-ABCD2345 – Probe, Erika",
    );
    expect(
      caseLabel({ ...base, contact_number: "9.010", kind: "change_request", reference: "B-EFGH6789" }),
    ).toBe("Antrag B-EFGH6789 – Probe, Erika (Nr. 9.010)");
    expect(resultText({ applications: 1, proof_files: 1 })).toBe(
      "1 Aufnahmeantrag gelöscht, 1 Nachweis gelöscht",
    );
  });

  it("schlägt ein Jahr nach dem Stichtag als Wiedervorlage vor", () => {
    expect(defaultDeferUntil("2031-02-01")).toBe("2032-02-01");
    expect(defaultDeferUntil("2028-02-29")).toBe("2029-03-01");
  });
});
