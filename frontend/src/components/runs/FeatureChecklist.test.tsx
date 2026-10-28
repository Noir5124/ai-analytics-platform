import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { FeatureOut } from "../../lib/runs";
import { FeatureChecklist } from "./FeatureChecklist";

const f = (over: Partial<FeatureOut> & { id: string }): FeatureOut => ({
  label: over.id,
  description: "",
  group: "descriptive",
  available: false,
  supported: true,
  reason: "Coming in a later update",
  ...over,
});

const features: FeatureOut[] = [
  f({ id: "data_quality", label: "Data quality report", group: "quality", available: true, reason: null }),
  f({ id: "kpis", label: "KPIs", group: "kpis" }),
  f({ id: "trends", label: "Trends", available: false, supported: false, reason: "Needs a date column" }),
];

describe("FeatureChecklist", () => {
  it("shows the locked cleaning row as checked and disabled", () => {
    render(<FeatureChecklist features={features} selected={[]} onChange={() => undefined} />);
    const cb = screen.getByRole("checkbox", { name: /Cleaning & preprocessing/ });
    expect(cb).toBeChecked();
    expect(cb).toBeDisabled();
    expect(screen.getByText("Always runs first")).toBeInTheDocument();
  });

  it("disables trends with its reason, linked via aria-describedby", () => {
    render(<FeatureChecklist features={features} selected={[]} onChange={() => undefined} />);
    const cb = screen.getByRole("checkbox", { name: /Trends/ });
    expect(cb).toBeDisabled();
    expect(screen.getByText("Needs a date column")).toBeInTheDocument();
    expect(cb).toHaveAccessibleDescription("Needs a date column");
  });

  it("shows Coming soon on unavailable features", () => {
    render(<FeatureChecklist features={features} selected={[]} onChange={() => undefined} />);
    expect(screen.getAllByText("Coming soon").length).toBeGreaterThanOrEqual(1);
    expect(screen.getByRole("checkbox", { name: /KPIs/ })).toBeDisabled();
  });

  it("Select all available selects only available and supported features", () => {
    const onChange = vi.fn();
    render(<FeatureChecklist features={features} selected={[]} onChange={onChange} />);
    fireEvent.click(screen.getByRole("button", { name: "Select all available" }));
    expect(onChange).toHaveBeenCalledWith(["data_quality"]);
  });

  it("toggles an available feature", () => {
    const onChange = vi.fn();
    render(<FeatureChecklist features={features} selected={[]} onChange={onChange} />);
    fireEvent.click(screen.getByRole("checkbox", { name: /Data quality report/ }));
    expect(onChange).toHaveBeenCalledWith(["data_quality"]);
  });
});

describe("FeatureChecklist options", () => {
  const withPrediction: FeatureOut[] = [f({ id: "prediction", label: "Prediction", group: "predictive", available: true, reason: null })];

  it("shows a feature's options only while it is checked", () => {
    const renderOptions = (id: string) => (id === "prediction" ? <p>target options</p> : null);
    const { rerender } = render(<FeatureChecklist features={withPrediction} selected={[]} onChange={() => undefined} renderOptions={renderOptions} />);
    expect(screen.queryByText("target options")).not.toBeInTheDocument();
    rerender(<FeatureChecklist features={withPrediction} selected={["prediction"]} onChange={() => undefined} renderOptions={renderOptions} />);
    expect(screen.getByText("target options")).toBeInTheDocument();
  });
});
