import { describe, expect, it } from "vitest";
import {
  approveWarning,
  caseKey,
  caseLabel,
  defaultDeferUntil,
  recordCountsText,
  resultText,
} from "./privacy";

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
  it("zeigt Buchhaltungsunterlagen je Jahr mit Anzahlen (0.9.3)", () => {
    const rec = {
      contact_name: "Buchhaltungsunterlagen 2027",
      contact_number: null,
      kind: "records" as const,
      iban_masked: null,
      reference: "2027",
    };
    expect(caseLabel(rec)).toBe("Buchhaltungsunterlagen 2027");
    expect(
      recordCountsText([
        { key: "invoices", label: "Rechnungen", count: 12 },
        { key: "documents", label: "Belege", count: 0 },
        { key: "transactions", label: "Kontoumsätze", count: 30 },
      ]),
    ).toBe("12 Rechnungen, 30 Kontoumsätze");
    expect(recordCountsText(undefined)).toBe("");
    expect(resultText({ invoices: 1, documents: 2, emails: 0 })).toBe(
      "1 Rechnung bereinigt, 2 Belege bereinigt (Dateien gelöscht)",
    );
    expect(approveWarning("records")).toContain("Beträge, Daten, Nummern");
    expect(approveWarning("circular")).toContain("nicht rückgängig");
    const cand = {
      ...rec,
      kind_label: "",
      contact_id: null,
      is_member: false,
      bank_account_id: null,
      application_id: null,
      change_request_id: null,
      records_year: 2027,
      due_on: "2036-01-01",
      basis: "",
      blockers: [],
      deferred_until: null,
      deferred_reason: null,
    };
    expect(caseKey(cand)).toBe("records-2027");
  });
});
