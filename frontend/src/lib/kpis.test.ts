import { describe, expect, it } from "vitest";
import { periodName } from "./kpis";

describe("periodName", () => {
  it.each([
    ["2024-09", "Sep"],
    ["2024-12", "Dec"],
    ["2024-Q2", "Q2"],
    ["2024-01-08", "8 Jan"],
    ["weird", "weird"],
    ["2024-13", "2024-13"],
  ])("%s -> %s", (label, expected) => {
    expect(periodName(label)).toBe(expected);
  });
});
