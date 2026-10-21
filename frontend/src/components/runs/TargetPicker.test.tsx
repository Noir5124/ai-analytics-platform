import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { TargetSuggestion } from "../../lib/predictions";
import { TargetPicker } from "./TargetPicker";

const targets: TargetSuggestion[] = [
  { column: "late_delivery", task: "classification", role: "late_flag", reason: "A key outcome for your niche; predicted as a class." },
  { column: "revenue", task: "regression", role: "revenue", reason: "A key outcome for your niche; predicted as a number." },
  { column: "unit_cost_extra", task: "regression", role: null, reason: "A numeric measure; predicted as a number." },
];

describe("TargetPicker", () => {
  it("groups suggestions into Recommended and Other and shows the task type", () => {
    render(<TargetPicker targets={targets} value="late_delivery" onChange={() => undefined} />);
    const recommended = screen.getByRole("group", { name: "Recommended" });
    expect(within(recommended).getAllByRole("option").map((o) => o.textContent)).toEqual([
      "late_delivery — Predict a category",
      "revenue — Predict a number",
    ]);
    const other = screen.getByRole("group", { name: "Other" });
    expect(within(other).getByRole("option", { name: "unit_cost_extra — Predict a number" })).toBeInTheDocument();
    expect(screen.getByText("Predict a category.")).toBeInTheDocument();
  });

  it("reports the chosen column", () => {
    const onChange = vi.fn();
    render(<TargetPicker targets={targets} value="late_delivery" onChange={onChange} />);
    fireEvent.change(screen.getByLabelText("Column to predict"), { target: { value: "revenue" } });
    expect(onChange).toHaveBeenCalledWith("revenue");
  });

  it("omits an empty group and explains when nothing can be predicted", () => {
    const { rerender } = render(<TargetPicker targets={[targets[2]]} value={null} onChange={() => undefined} />);
    expect(screen.queryByRole("group", { name: "Recommended" })).not.toBeInTheDocument();
    rerender(<TargetPicker targets={[]} value={null} onChange={() => undefined} />);
    expect(screen.getByText(/No column in this dataset can be predicted/)).toBeInTheDocument();
  });
});
