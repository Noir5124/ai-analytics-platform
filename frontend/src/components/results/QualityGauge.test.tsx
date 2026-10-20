import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { QualityGauge } from "./QualityGauge";

describe("QualityGauge", () => {
  it("shows the rounded score and a positive delta in success tone", () => {
    render(<QualityGauge score={87.46} delta={4.24} />);
    expect(screen.getByText("87")).toBeInTheDocument();
    const chip = screen.getByText(/from before/);
    expect(chip).toHaveTextContent("▲ +4.2 from before");
    expect(chip.className).toMatch(/text-success/);
  });

  it("shows a negative delta in danger tone", () => {
    render(<QualityGauge score={70} delta={-1.5} />);
    const chip = screen.getByText(/from before/);
    expect(chip).toHaveTextContent("▼ -1.5 from before");
    expect(chip.className).toMatch(/text-danger/);
  });

  it("says Not enough data instead of a number when there is no score", () => {
    render(<QualityGauge score={null} delta={null} />);
    expect(screen.getByText("Not enough data")).toBeInTheDocument();
    expect(screen.queryByText(/from before/)).not.toBeInTheDocument();
  });

  it("exposes the score to assistive tech", () => {
    render(<QualityGauge score={92} delta={0} />);
    expect(screen.getByRole("img", { name: /Data quality score 92 out of 100/ })).toBeInTheDocument();
    expect(screen.getByText("No change from before")).toBeInTheDocument();
  });
});
