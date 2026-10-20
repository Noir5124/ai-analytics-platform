import "@testing-library/jest-dom/vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { ColumnProfile } from "../lib/datasets";
import { RoleTable } from "./RoleTable";

const col = (over: Partial<ColumnProfile>): ColumnProfile => ({
  type: "numeric",
  role: "revenue",
  confidence: 0.9,
  missing_pct: 0,
  unique_count: 5,
  sample_values: ["1", "2"],
  ...over,
});

describe("RoleTable", () => {
  it("renders confidence badges", () => {
    render(
      <RoleTable
        columns={{ a: col({ confidence: 0.9 }), b: col({ confidence: 0.7 }), c: col({ role: null, confidence: 0.4 }) }}
        onChange={vi.fn()}
      />,
    );
    expect(screen.getByText("High")).toBeInTheDocument();
    expect(screen.getByText("Medium")).toBeInTheDocument();
    expect(screen.getByText("Low / unmapped")).toBeInTheDocument();
  });

  it("calls onChange with column and role, and null for no role", () => {
    const onChange = vi.fn();
    render(<RoleTable columns={{ a: col({}) }} onChange={onChange} />);
    const select = screen.getByLabelText("Role for a");
    fireEvent.change(select, { target: { value: "cost" } });
    expect(onChange).toHaveBeenCalledWith("a", "cost");
    fireEvent.change(select, { target: { value: "" } });
    expect(onChange).toHaveBeenCalledWith("a", null);
  });

  it("marks user-edited columns", () => {
    render(<RoleTable columns={{ a: col({ source: "user" }) }} onChange={vi.fn()} />);
    expect(screen.getByText("edited")).toBeInTheDocument();
  });

  it("shows Manual instead of confidence for user-set roles", () => {
    render(<RoleTable columns={{ a: col({ source: "user", role: "cost", confidence: 0.2 }) }} onChange={vi.fn()} />);
    expect(screen.getByText("Manual")).toBeInTheDocument();
    expect(screen.queryByText("Low / unmapped")).not.toBeInTheDocument();
  });
});
