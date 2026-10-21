import { describe, expect, it } from "vitest";
import { kpiCategory, trendColour } from "./kpiVisual";

describe("trendColour", () => {
  it.each([
    ["higher_is_better", 2, "success"],
    ["higher_is_better", -2, "danger"],
    ["lower_is_better", 2, "danger"],
    ["lower_is_better", -2, "success"],
    ["neutral", 2, "primary"],
    ["higher_is_better", 0, "primary"],
  ] as const)("%s with delta %s is %s", (direction, delta, expected) => {
    expect(trendColour({ direction, delta })).toBe(expected);
  });
  it("is primary without a delta or when the latest period was skipped", () => {
    expect(trendColour({ direction: "higher_is_better" })).toBe("primary");
    expect(trendColour({ direction: "higher_is_better", delta: 5, skipped_last_period: true })).toBe("primary");
  });
});

describe("kpiCategory", () => {
  it.each([
    ["sum(revenue) - sum(cost)", "money"],
    ["mean(lead_time)", "operations"],
    ["share(inventory_level < reorder_point) * 100", "operations"],
    ["share(late_flag) * 100", "quality"],
    ["mean(defect_rate)", "quality"],
    ["count_distinct(customer_id)", "people"],
    ["mean(satisfaction)", "people"],
    ["sum(clicks) / sum(impressions)", "marketing"],
    ["count_distinct(order_id)", "other"],
    ["unknown(thing)", "other"],
  ] as const)("%s -> %s", (formula, expected) => {
    expect(kpiCategory({ formula })).toBe(expected);
  });
});
