import { formatEuro } from "./contributions";
import { formatDate } from "../components/format";

/** Übersicht (Dashboard, V-UI-03, ab 0.7.2). */
export type DashboardMetric = {
  label: string;
  count: number | null;
  amount: string | null;
  day: string | null;
  link: string | null;
  note: string | null;
  attention: boolean;
};

export type DashboardTile = {
  key: string;
  title: string;
  metrics: DashboardMetric[];
  link: string | null;
  note: string | null;
};

export type Dashboard = { today: string; tiles: DashboardTile[] };

/** Rechte, mit denen mindestens eine Kachel erscheint (wie `app/services/dashboard.py`). */
export const DASHBOARD_PERMS = [
  "members.read",
  "receivables.read",
  "receivables.manage",
  "finance.read",
  "finance.debits.prepare",
  "finance.debits.approve",
  "accounting.read",
  "accounting.write",
  "accounting.finalize",
  "accounting.close",
  "accounting.export",
  "accounting.master_data",
  "portal.applications",
].join("|");

/** Hauptwert und Zusatz einer Kennzahl: Anzahl (mit Betrag darunter), sonst Betrag, sonst Datum. */
export function metricText(m: DashboardMetric): { value: string; extra: string | null } {
  if (m.count !== null)
    return { value: String(m.count), extra: m.amount !== null ? formatEuro(m.amount) : null };
  if (m.amount !== null) return { value: formatEuro(m.amount), extra: null };
  if (m.day !== null) return { value: formatDate(m.day), extra: null };
  return { value: "–", extra: null };
}
