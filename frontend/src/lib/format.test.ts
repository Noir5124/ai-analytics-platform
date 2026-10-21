import { describe, expect, it } from "vitest";
import { formatAxis, formatValue } from "./format";

describe("formatValue", () => {
  it.each([
    [1234567.891, "currency", "1,234,567.89"],
    [5, "currency", "5.00"],
    [12.345, "percent", "12.3%"],
    [100, "percent", "100.0%"],
    [12.34, "hours", "12.3 h"],
    [3, "days", "3 days"],
    [120.46, "km", "120.5 km"],
    [2.5, "kg", "2.5 kg"],
    [12345.6, "count", "12,346"],
    [4.25, "score", "4.3"],
    [0.4567, "ratio", "0.46"],
    [1234.5, "none", "1,234.5"],
    [1234.5, undefined, "1,234.5"],
    [0.0004, "none", "0.0004"],
    [0, "none", "0"],
  ])("formats %s as %s", (value, unit, expected) => {
    expect(formatValue(value, unit)).toBe(expected);
  });

  it("shows a dash for missing values", () => {
    expect(formatValue(null, "currency")).toBe("—");
    expect(formatValue(undefined, "count")).toBe("—");
    expect(formatValue(Number.NaN, "count")).toBe("—");
  });
});

describe("formatAxis", () => {
  it("compacts large numbers", () => {
    expect(formatAxis(1500)).toBe("1.5K");
    expect(formatAxis(2_300_000)).toBe("2.3M");
    expect(formatAxis(42)).toBe("42");
    expect(formatAxis(12, "percent")).toBe("12%");
  });
});
