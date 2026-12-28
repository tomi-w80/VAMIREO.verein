import { describe, expect, it } from "vitest";
import { changeLabel, monthYear, statisticsParams } from "./statistics";

describe("Mitgliederstatistik und Beitrags-Soll/Ist", () => {
  it("lässt leere Filter weg und setzt den Vorjahresvergleich nur auf Wunsch", () => {
    expect(
      statisticsParams({ date_from: "2027-01-01", date_to: "2027-12-31", compare: false }).toString(),
    ).toBe("date_from=2027-01-01&date_to=2027-12-31");
    expect(
      statisticsParams({
        date_from: "2027-01-01",
        date_to: "2027-12-31",
        compare: true,
        contribution_type_id: "t1",
      }).toString(),
    ).toBe("date_from=2027-01-01&date_to=2027-12-31&contribution_type_id=t1&compare=true");
  });

  it("zeigt die Veränderung zum Vorjahr", () => {
    expect(changeLabel(5, 3)).toBe("+2");
    expect(changeLabel(3, 4)).toBe("−1");
    expect(changeLabel(3, 3)).toBe("±0");
    expect(changeLabel(3, null)).toBe("");
  });

  it("formatiert Monate", () => {
    expect(monthYear("2027-02-01")).toBe("02/2027");
  });
});
