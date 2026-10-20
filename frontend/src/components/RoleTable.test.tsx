import "@testing-library/jest-dom/vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { ColumnProfile } from "../lib/datasets";
import { RoleTable } from "./RoleTable";

const col = (over: Partial<ColumnProfile>): ColumnProfile => ({
  type: "numeric",
  role: "revenue",
  usage: "kpi_role",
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
        columns={{ a: col({ confidence: 0.9 }), b: col({ confidence: 0.7 }), c: col({ role: null, usage: "excluded", type: "text", confidence: 0.4 }) }}
        onChange={vi.fn()}
      />,
    );
    expect(screen.getByText("High")).toBeInTheDocument();
    expect(screen.getByText("Medium")).toBeInTheDocument();
    expect(screen.getByText("Low / unmapped")).toBeInTheDocument();
  });

  it("groups rows into sections by usage", () => {
    render(
      <RoleTable
        columns={{
          rev: col({}),
          qty: col({ role: null, usage: "measure" }),
          city: col({ role: null, usage: "dimension", type: "categorical" }),
          ident: col({ role: null, usage: "excluded", type: "id" }),
        }}
        onChange={vi.fn()}
      />,
    );
    const headings = screen.getAllByRole("heading", { level: 3 }).map((h) => h.textContent);
    expect(headings).toEqual([expect.stringContaining("KPI roles"), expect.stringContaining("Measures"), expect.stringContaining("Dimensions"), expect.stringContaining("Excluded")]);
    expect(screen.getByText("Numeric columns used in analysis, trends and predictions")).toBeInTheDocument();
    expect(screen.getByText("Identifiers and free text — not analysed")).toBeInTheDocument();
  });

  it("shows Used in analysis for a measure row", () => {
    render(<RoleTable columns={{ q: col({ role: null, usage: "measure", confidence: 0 }) }} onChange={vi.fn()} />);
    expect(screen.getByText("Used in analysis")).toBeInTheDocument();
    expect(screen.queryByText("Low / unmapped")).not.toBeInTheDocument();
  });

  it("only offers roles matching the column type, grouped", () => {
    render(<RoleTable columns={{ a: col({}) }} onChange={vi.fn()} />);
    const select = screen.getByLabelText("Role for a");
    expect(select.querySelector('option[value="city"]')).toBeNull();
    expect(select.querySelector('option[value="delivery_time"]')).not.toBeNull();
    expect(select.querySelector('option[value="date"]')).toBeNull();
    expect(select.querySelectorAll("optgroup").length).toBeGreaterThan(1);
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

  it("warns which column a single-column role pick will replace", () => {
    render(
      <RoleTable
        columns={{
          sales: col({ role: "revenue" }),
          total: col({ role: "revenue", source: "user", usage: "kpi_role" }),
        }}
        onChange={vi.fn()}
      />,
    );
    expect(screen.getByText("Will replace sales")).toBeInTheDocument();
  });

  it("does not warn for multi roles or when no other column holds the role", () => {
    render(
      <RoleTable
        columns={{
          a: col({ role: "cost" }),
          b: col({ role: "cost", source: "user" }),
          c: col({ role: "revenue", source: "user" }),
        }}
        onChange={vi.fn()}
      />,
    );
    expect(screen.queryByText(/Will replace/)).not.toBeInTheDocument();
  });
});
