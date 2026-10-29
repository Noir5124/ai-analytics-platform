import { describe, expect, it } from "vitest";
import { distinctFormatter, distinctPair, formatAxis, formatValue, formatValueCompact, isCompacted } from "./format";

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

describe("formatValueCompact", () => {
  it.each([
    [156_312_345.67, "currency", "156.3M"],
    [1_000_000, "count", "1M"],
    [-2_500_000, "currency", "-2.5M"],
    [3_400_000_000, "none", "3.4B"],
    [2_500_000, "km", "2.5M km"],
    [999_999.5, "currency", "999,999.50"],
    [12.5, "percent", "12.5%"],
    [1_500_000, "percent", "1,500,000.0%"],
  ])("%s %s -> %s", (value, unit, expected) => {
    expect(formatValueCompact(value, unit)).toBe(expected);
  });

  it("says when a value was shortened", () => {
    expect(isCompacted(1_200_000, "currency")).toBe(true);
    expect(isCompacted(1_200, "currency")).toBe(false);
    expect(isCompacted(null, "currency")).toBe(false);
  });
});

describe("distinctPair", () => {
  it("adds digits only when two different numbers would look equal", () => {
    expect(distinctPair(0.0812, 0.0835)).toEqual(["0.0812", "0.0835"]);
    expect(distinctPair(0.081, 0.0835)).toEqual(["0.081", "0.0835"]);
    expect(distinctPair(34.31, 34.39)).toEqual(["34.31", "34.39"]);
    expect(distinctPair(11540, 12000)).toEqual(["11,540", "12,000"]);
  });
  it("keeps equal numbers equal and stops at four significant digits", () => {
    expect(distinctPair(0.08, 0.08)).toEqual(["0.08", "0.08"]);
    expect(distinctPair(0.0812341, 0.0812344)[0]).toBe(distinctPair(0.0812341, 0.0812344)[1]);
  });
  it("picks one precision for a whole column", () => {
    const f = distinctFormatter([0.0812, 0.0835, 0.2], (v) => v.toFixed(2));
    expect([0.0812, 0.0835, 0.2].map(f)).toEqual(["0.0812", "0.0835", "0.2"]);
  });
});
