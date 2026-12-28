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

describe("Beitragsänderungen (0.6.2)", () => {
  it("unterscheidet offene und entschiedene Anträge", async () => {
    const { isChangeOpen, changeBadge } = await import("./changeRequests");
    expect(isChangeOpen("received")).toBe(true);
    expect(isChangeOpen("question")).toBe(true);
    expect(isChangeOpen("approved")).toBe(false);
    expect(changeBadge("approved")).toBe("badge ok");
    expect(changeBadge("in_review")).toBe("badge warn");
    expect(changeBadge("rejected")).toBe("badge");
  });
});
