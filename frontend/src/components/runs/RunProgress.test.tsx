import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { RunOut } from "../../lib/runs";
import { RunProgress } from "./RunProgress";

const run: RunOut = {
  id: "r1",
  dataset_id: "d1",
  dataset_name: "sales.csv",
  niches: ["finance"],
  status: "running",
  progress: 45,
  created_at: "2026-10-20T10:00:00Z",
  finished_at: null,
  features: ["data_quality"],
  current_stage: "quality",
  stage_errors: {},
  error: null,
  stages: [
    { module: "profile", label: "Profiling", status: "done" },
    { module: "cleaning", label: "Cleaning", status: "running" },
    { module: "quality", label: "Data quality", status: "pending" },
  ],
};

describe("RunProgress", () => {
  it("exposes progress via a progressbar", () => {
    render(<RunProgress run={run} />);
    const bar = screen.getByRole("progressbar");
    expect(bar).toHaveAttribute("aria-valuenow", "45");
    expect(screen.getByText("45%")).toBeInTheDocument();
  });

  it("renders every stage with its state", () => {
    render(<RunProgress run={run} />);
    expect(screen.getByText("Profiling").closest("li")).toHaveAttribute("data-status", "done");
    expect(screen.getByText("Cleaning").closest("li")).toHaveAttribute("data-status", "running");
    expect(screen.getByText("Data quality").closest("li")).toHaveAttribute("data-status", "pending");
    expect(screen.getByLabelText("Cleaning: running")).toBeInTheDocument();
  });
});
