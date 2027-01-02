/** Löschliste und Auskunft nach Art. 15 DSGVO (0.5.5, OE-15). */

export type DeletionKind =
  "contact" | "bank_account" | "application" | "change_request" | "circular" | "records";

/** Anzahl der Unterlagen einer Art in einem Jahreseintrag (0.9.3, LB-1). */
export interface RecordCount {
  key: string;
  label: string;
  count: number;
}

export interface DeletionCandidate {
  kind: DeletionKind;
  kind_label: string;
  /** Leer bei Aufnahmeanträgen (0.6.2, W-13): Name aus dem Antrag. */
  contact_id: string | null;
  contact_number: string | null;
  contact_name: string;
  is_member: boolean;
  bank_account_id: string | null;
  iban_masked: string | null;
  application_id: string | null;
  change_request_id: string | null;
  /** 0.7.4: Rundschreiben (Text, Anhänge, Empfänger) 3 Jahre nach dem Versandjahr */
  circular_id?: string | null;
  /** 0.9.3: Buchhaltungsunterlagen eines Kalenderjahres mit Anzahlen je Art */
  records_year?: number | null;
  record_counts?: RecordCount[];
  reference: string | null;
  due_on: string;
  basis: string;
  blockers: string[];
  deferred_until: string | null;
  deferred_reason: string | null;
}

export interface DeletionRequest {
  id: string;
  kind: DeletionKind;
  kind_label: string;
  status: "proposed" | "executed" | "deferred";
  contact_id: string | null;
  contact_number: string | null;
  contact_name: string;
  bank_account_id: string | null;
  iban_masked: string | null;
  application_id: string | null;
  change_request_id: string | null;
  /** 0.7.4: Rundschreiben (Text, Anhänge, Empfänger) 3 Jahre nach dem Versandjahr */
  circular_id?: string | null;
  records_year?: number | null;
  /** Offene Vorschläge: aktuell fällige Anzahlen; ausgeführt: bereinigte Anzahlen */
  record_counts?: RecordCount[];
  reference: string | null;
  due_on: string;
  proposed_at: string;
  proposed_by_name: string | null;
  proposal_note: string | null;
  approved_by_name: string | null;
  executed_at: string | null;
  result: Record<string, number>;
  decided_at: string | null;
  decided_by_name: string | null;
  decision_reason: string | null;
  deferred_until: string | null;
  /** Aktuelle Sperrgründe eines offenen Vorschlags; null = nicht mehr fällig. */
  blockers: string[] | null;
  can_approve: boolean;
  version: number;
}

export interface DeletionOverview {
  today: string;
  candidates: DeletionCandidate[];
  deferred: DeletionCandidate[];
  proposals: DeletionRequest[];
  history: DeletionRequest[];
}

const RESULT_LABELS: Record<string, [string, string]> = {
  contacts: ["Person anonymisiert", "Personen anonymisiert"],
  fields: ["Angabe geleert", "Angaben geleert"],
  contact_persons: ["Ansprechpartner entfernt", "Ansprechpartner entfernt"],
  custom_values: ["Zusatzfeld geleert", "Zusatzfelder geleert"],
  bank_accounts: ["Bankverbindung gelöscht", "Bankverbindungen gelöscht"],
  mandates: ["Mandat geleert", "Mandate geleert"],
  mandates_revoked: ["Mandat widerrufen", "Mandate widerrufen"],
  import_sources: ["Importherkunft geleert", "Importherkünfte geleert"],
  import_rows: ["Importzeile geleert", "Importzeilen geleert"],
  contribution_notes: ["Beitragsnotiz geleert", "Beitragsnotizen geleert"],
  applications: ["Aufnahmeantrag gelöscht", "Aufnahmeanträge gelöscht"],
  proof_files: ["Nachweis gelöscht", "Nachweise gelöscht"],
  change_requests: ["Antrag auf Beitragsänderung gelöscht", "Anträge auf Beitragsänderung gelöscht"],
  recipients: ["Empfänger gelöscht", "Empfänger gelöscht"],
  emails: ["E-Mail gelöscht", "E-Mails gelöscht"],
  attachments: ["Anhang gelöscht", "Anhänge gelöscht"],
  history: ["Historieneintrag gelöscht", "Historieneinträge gelöscht"],
  circular_recipients: ["Rundschreiben-Empfänger geleert", "Rundschreiben-Empfänger geleert"],
  invoices: ["Rechnung bereinigt", "Rechnungen bereinigt"],
  files: ["Rechnungsdatei gelöscht", "Rechnungsdateien gelöscht"],
  transactions: ["Kontoumsatz bereinigt", "Kontoumsätze bereinigt"],
  imports: ["Kontoauszug-Import bereinigt", "Kontoauszug-Importe bereinigt"],
  documents: ["Beleg bereinigt (Datei gelöscht)", "Belege bereinigt (Dateien gelöscht)"],
  batches: ["Lastschriftstapel bereinigt", "Lastschriftstapel bereinigt"],
  letters: ["Mahnschreiben bereinigt", "Mahnschreiben bereinigt"],
  donations: ["Zuwendung bereinigt", "Zuwendungen bereinigt"],
  receipts: ["Zuwendungsbestätigung bereinigt", "Zuwendungsbestätigungen bereinigt"],
};

/** Umfang einer Ausführung als lesbarer Text, z. B. „1 Person anonymisiert, 7 Angaben geleert“. */
export function resultText(result: Record<string, number>): string {
  return Object.entries(result)
    .filter(([, n]) => n > 0)
    .map(([k, n]) => {
      const [one, many] = RESULT_LABELS[k] ?? [k, k];
      return `${n} ${n === 1 ? one : many}`;
    })
    .join(", ");
}

/** Bezeichnung eines Falls, z. B. „Probe, Erika (Nr. 9.010)“ bzw. mit maskierter IBAN. */
export function caseLabel(c: {
  contact_name: string;
  contact_number: string | null;
  kind: DeletionKind;
  iban_masked: string | null;
  reference?: string | null;
}): string {
  const base = c.contact_number ? `${c.contact_name} (Nr. ${c.contact_number})` : c.contact_name;
  if (c.kind === "application" || c.kind === "change_request")
    return `Antrag ${c.reference ?? ""}${base ? ` – ${base}` : ""}`;
  if (c.kind === "circular") return `${c.reference ?? ""} – ${base}`;
  if (c.kind === "records") return base;
  if (c.kind !== "bank_account") return base;
  return `${base} – ${c.iban_masked ?? "Bankdaten gelöscht"}`;
}

/** Eindeutiger Schlüssel und Angaben eines Falls für Vorschlag und Zurückstellen. */
export function caseTarget(c: DeletionCandidate) {
  return {
    kind: c.kind,
    contact_id: c.contact_id,
    bank_account_id: c.bank_account_id,
    application_id: c.application_id,
    change_request_id: c.change_request_id,
    circular_id: c.circular_id ?? null,
    records_year: c.records_year ?? null,
  };
}

export function caseKey(c: DeletionCandidate): string {
  if (c.kind === "records") return `records-${c.records_year}`;
  return `${c.kind}-${c.application_id ?? c.change_request_id ?? c.circular_id ?? c.bank_account_id ?? c.contact_id}`;
}

/** Anzahlen eines Jahreseintrags, z. B. „12 Rechnungen, 30 Kontoumsätze“. */
export function recordCountsText(counts: RecordCount[] | undefined): string {
  return (counts ?? [])
    .filter((c) => c.count > 0)
    .map((c) => `${c.count} ${c.label}`)
    .join(", ");
}

/** Warnhinweis vor der endgültigen Freigabe je Art. */
export function approveWarning(kind: DeletionKind): string {
  switch (kind) {
    case "contact":
      return (
        "Name, Anschrift, Geburtsdatum, Kontaktdaten, Notizen, Zusatzfelder, Ansprechpartner und alle Bankdaten " +
        "dieser Person werden endgültig entfernt. Mitgliedsnummer, Mitgliedszeitraum und Funktionen bleiben ohne " +
        "Personenbezug. Das lässt sich nicht rückgängig machen."
      );
    case "bank_account":
      return (
        "IBAN, BIC, Kontoinhaber und Bank dieser Verbindung werden endgültig gelöscht, ihre Mandate widerrufen " +
        "und geleert; die Mandatsreferenz bleibt. Das lässt sich nicht rückgängig machen."
      );
    case "records":
      return (
        "Dateien (Rechnungs-PDF, E-Rechnung, Belegdateien, Lastschrift- und Auszugsdateien) und der Personenbezug " +
        "(Namen, Anschriften, IBAN, Verwendungszwecke, E-Mails, Bemerkungen) dieses Jahres werden endgültig " +
        "gelöscht, die Verknüpfung zu den Kontakten entfernt. Beträge, Daten, Nummern, Beitragsarten und " +
        "Klassifikation bleiben für Auswertungen. Das lässt sich nicht rückgängig machen."
      );
    default:
      return "Der Fall wird endgültig gelöscht. Das lässt sich nicht rückgängig machen.";
  }
}

/** Vorgabe für „Zurückstellen bis“: ein Jahr nach dem Stichtag. */
export function defaultDeferUntil(today: string): string {
  const [y = 0, m = 1, d = 1] = today.split("-").map(Number);
  const target = new Date(Date.UTC(y + 1, m - 1, d));
  return target.toISOString().slice(0, 10);
}
