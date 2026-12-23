import { describe, expect, it } from "vitest";
import { CONNECTION_STATUS, RUN_STATE, openRun, type BankConnection, type BankRun } from "./banking";

function run(state: BankRun["state"], id: string = state): BankRun {
  return {
    id, connection_id: "c", kind: "sync", state, simulation: true, finance_account_id: null, date_from: null,
    date_to: null, tan_challenge: null, decoupled: false, expires_at: null, statement_import_id: null, error: null,
    created_at: "2027-03-15T10:00:00Z", finished_at: null,
  }; // prettier-ignore
}

describe("Bankzugänge (0.4.4)", () => {
  it("findet den offenen Vorgang eines Bankzugangs", () => {
    const c = { runs: [run("completed"), run("tan_required", "offen"), run("failed")] } as BankConnection;
    expect(openRun(c)?.id).toBe("offen");
    expect(openRun({ runs: [run("expired"), run("cancelled")] } as BankConnection)).toBeUndefined();
  });

  it("kennzeichnet Sperre und Fehlschläge als Fehler", () => {
    expect(CONNECTION_STATUS.locked[1]).toBe("badge err");
    expect(CONNECTION_STATUS.synchronized[1]).toBe("badge ok");
    expect(RUN_STATE.failed[1]).toBe("badge err");
    expect(RUN_STATE.tan_required[0]).toBe("wartet auf Freigabe");
  });
});
