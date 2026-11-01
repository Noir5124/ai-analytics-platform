import { describe, expect, it, vi } from "vitest";
import { buildCommands, rankCommands } from "./commands";
import type { RunSummary } from "./runs";

const run: RunSummary = { id: "r1", dataset_id: "d", dataset_name: "dataset_x", niches: ["finance"], status: "done", progress: 100, created_at: "", finished_at: null };

function ctx(over = {}) {
  return {
    navigate: vi.fn(),
    runs: [run],
    currentRunId: null,
    tabs: [{ id: "kpis", label: "KPIs" }],
    toggleTheme: vi.fn(),
    logout: vi.fn(),
    openAssistant: null,
    ...over,
  };
}

describe("buildCommands", () => {
  it("omits the assistant action and tab commands when unavailable", () => {
    const labels = buildCommands(ctx()).map((c) => c.label);
    expect(labels).not.toContain("Ask the assistant");
    expect(labels).not.toContain("KPIs");
  });
  it("adds them when available", () => {
    const labels = buildCommands(ctx({ currentRunId: "r1", openAssistant: () => undefined })).map((c) => c.label);
    expect(labels).toContain("Ask the assistant");
    expect(labels).toContain("KPIs");
  });
  it("navigates to runs and tabs", () => {
    const c = ctx({ currentRunId: "r1" });
    const cmds = buildCommands(c);
    cmds.find((x) => x.id === "run:r1")!.run();
    expect(c.navigate).toHaveBeenCalledWith("/runs/r1");
    cmds.find((x) => x.id === "tab:kpis")!.run();
    expect(c.navigate).toHaveBeenCalledWith("/runs/r1?tab=kpis");
  });
});

describe("rankCommands", () => {
  const cmds = buildCommands(ctx());
  it("ranks a prefix match above a word match", () => {
    const r = rankCommands(cmds, "dat").map((c) => c.label);
    expect(r.indexOf("Datasets")).toBeLessThan(r.indexOf("Run: dataset_x"));
  });
  it("returns nothing for no match", () => {
    expect(rankCommands(cmds, "zzz")).toEqual([]);
  });
  it("keeps group order for an empty query", () => {
    expect(rankCommands(cmds, "")[0].group).toBe("Navigate");
  });
  it("is case-insensitive", () => {
    expect(rankCommands(cmds, "DATASETS")[0].label).toBe("Datasets");
  });
});
