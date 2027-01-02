import { describe, expect, it } from "vitest";
import { trainingTitle } from "./TrainingBanner";

describe("Übungsinstallation (0.9.4)", () => {
  it("kennzeichnet den Fenstertitel nur in der Übung und nur einmal", () => {
    expect(trainingTitle("VAMIREO.verein", true)).toBe("ÜBUNG – VAMIREO.verein");
    expect(trainingTitle("ÜBUNG – VAMIREO.verein", true)).toBe("ÜBUNG – VAMIREO.verein");
    expect(trainingTitle("VAMIREO.verein", false)).toBe("VAMIREO.verein");
    expect(trainingTitle("VAMIREO.verein", undefined)).toBe("VAMIREO.verein");
  });
});
