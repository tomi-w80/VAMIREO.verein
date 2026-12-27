import { describe, expect, it } from "vitest";
import { isOpen, statusBadge } from "./applications";

describe("Aufnahmeanträge", () => {
  it("unterscheidet offene und entschiedene Anträge", () => {
    expect(isOpen("received")).toBe(true);
    expect(isOpen("in_review")).toBe(true);
    expect(isOpen("question")).toBe(true);
    expect(isOpen("accepted")).toBe(false);
    expect(isOpen("rejected")).toBe(false);
    expect(isOpen("withdrawn")).toBe(false);
  });

  it("kennzeichnet den Status", () => {
    expect(statusBadge("accepted")).toBe("badge ok");
    expect(statusBadge("received")).toBe("badge warn");
    expect(statusBadge("rejected")).toBe("badge");
  });
});
