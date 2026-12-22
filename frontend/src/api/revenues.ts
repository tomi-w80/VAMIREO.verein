/** Erlöse und Rechnungen über Erlöse (Phase 0.3.5, Festlegung S-2): Der Verein hinterlegt Bezeichnung,
 * Einzelpreis netto und die steuerliche Behandlung; Rechnungen übernehmen die Angaben als Kopie. */

export type TaxCategory = "S" | "E" | "O";

/** Auswahl im Dialog „Erlös“: steuerpflichtig mit Satz oder steuerfrei bzw. nicht steuerbar mit 0 %. */
export const TAX_CATEGORY_LABELS: Record<TaxCategory, string> = {
  S: "Steuerpflichtig – mit Umsatzsteuer (Steuersatz angeben)",
  E: "Steuerfrei – 0 % Umsatzsteuer (z. B. Kleinunternehmer nach § 19 UStG, Steuerbefreiung)",
  O: "Nicht steuerbar – 0 % Umsatzsteuer (z. B. kein Leistungsaustausch)",
};

export interface RevenueItem {
  id: string;
  name: string;
  description: string | null;
  unit: string | null;
  /** Einzelpreis netto */
  unit_price: string;
  tax_category: TaxCategory;
  tax_rate: string;
  tax_note: string | null;
  /** z. B. „19 % USt.“ oder „steuerfrei (0 %)“ */
  tax_label: string;
  /** Einzelpreis inkl. Umsatzsteuer (nur Anzeige) */
  gross_price: string;
  active: boolean;
  /** in Rechnungen verwendet: nur noch deaktivieren, nicht löschen */
  used: boolean;
  updated_at: string;
  version: number;
}

export interface RevenueItemIn {
  name: string;
  description: string | null;
  unit: string | null;
  unit_price: string;
  tax_category: TaxCategory;
  tax_rate: string;
  tax_note: string | null;
  active: boolean;
}

export interface LineIn {
  revenue_item_id: string;
  quantity: string;
  label: string | null;
  detail: string | null;
  unit_price: string | null;
}

export interface RevenueInvoiceIn {
  recipient_contact_id: string;
  service_start: string;
  service_end: string | null;
  payment_term_id: string | null;
  subject: string;
  intro: string;
  closing: string;
  payment_note: string;
  lines: LineIn[];
  /** E-Rechnung (0.3.8); weggelassen = Vorgabe des Empfängers */
  einvoice_format?: "xrechnung" | "zugferd" | null;
  buyer_reference?: string | null;
  einvoice_email?: string | null;
}

export const DEFAULT_TEXTS = {
  subject: "",
  intro: "",
  closing: "Mit freundlichen Grüßen\n{vereinsname}",
  payment_note: "",
};

/** Platzhalter, die auf Rechnungen über Erlöse keinen Wert haben */
export const UNAVAILABLE_PLACEHOLDERS = ["tarif", "mandatsreferenz"];

// ------------------------------------------------------------------------------- Vorschau der Berechnung

/** „12.34“ bzw. „12,34“ → 1234 Cent; null bei ungültiger Eingabe (höchstens zwei Nachkommastellen). */
export function toCents(v: string): number | null {
  const m = /^(\d+)(?:[.,](\d{1,2}))?$/.exec(v.trim());
  if (!m) return null;
  return Number(m[1]) * 100 + Number(((m[2] ?? "") + "00").slice(0, 2));
}

/** Menge mit höchstens drei Nachkommastellen → Tausendstel; null bei ungültiger Eingabe. */
export function toMilli(v: string): number | null {
  const m = /^(\d+)(?:[.,](\d{1,3}))?$/.exec(v.trim());
  if (!m) return null;
  return Number(m[1]) * 1000 + Number(((m[2] ?? "") + "000").slice(0, 3));
}

/** Kaufmännisch gerundete Division ganzer, nicht negativer Zahlen. */
const divRound = (a: number, b: number) => Math.floor((2 * a + b) / (2 * b));

export const centsToAmount = (c: number) => `${Math.floor(c / 100)}.${String(c % 100).padStart(2, "0")}`;

export interface PreviewLine {
  quantity: string;
  unitPrice: string;
  category: TaxCategory;
  /** Satz in Prozent, z. B. „19.00“ */
  rate: string;
  note: string | null;
}

export interface PreviewGroup {
  category: TaxCategory;
  rate: string;
  note: string | null;
  net: number;
  tax: number;
}

/** Gleiche Rechenregel wie der Server (EN 16931): Position = Menge × Preis gerundet; Steuer je Satz einmal
 * gerundet. Nur Vorschau – maßgeblich ist die Berechnung des Servers. null, wenn eine Eingabe ungültig ist. */
export function previewTotals(
  lines: PreviewLine[],
): { net: number; tax: number; groups: PreviewGroup[] } | null {
  const groups: PreviewGroup[] = [];
  for (const l of lines) {
    const q = toMilli(l.quantity);
    const p = toCents(l.unitPrice);
    const r = toCents(l.rate);
    if (q === null || p === null || r === null || q === 0) return null;
    const net = divRound(q * p, 1000);
    const note = l.category === "S" ? null : l.note;
    let g = groups.find((x) => x.category === l.category && x.rate === l.rate && x.note === note);
    if (!g) {
      g = { category: l.category, rate: l.rate, note, net: 0, tax: 0 };
      groups.push(g);
    }
    g.net += net;
  }
  for (const g of groups) {
    const r = toCents(g.rate) ?? 0;
    g.tax = g.category === "S" ? divRound(g.net * r, 10000) : 0;
  }
  return {
    net: groups.reduce((s, g) => s + g.net, 0),
    tax: groups.reduce((s, g) => s + g.tax, 0),
    groups,
  };
}

export function rateLabel(rate: string): string {
  const [i = "0", f = ""] = rate.split(".");
  const frac = f.replace(/0+$/, "");
  return `${i}${frac ? "," + frac : ""} %`;
}
