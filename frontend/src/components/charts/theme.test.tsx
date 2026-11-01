import { act, render, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { ChartSpec } from "../../lib/charts";
import { ThemeProvider, useTheme } from "../../theme/ThemeProvider";
import { ChartCard } from "./ChartCard";
import { LineAreaChart } from "./LineAreaChart";
import { surfaceColor } from "./exportChart";

vi.mock("recharts", async () => {
  const React = await import("react");
  const Stub = (name: string) => (p: Record<string, unknown>) => React.createElement("div", { "data-testid": name, "data-stroke": p.stroke as string }, p.children as never);
  return {
    ResponsiveContainer: ({ children }: { children: never }) => children,
    AreaChart: Stub("chart"), LineChart: Stub("chart"),
    Line: Stub("line"), Area: Stub("line"),
    CartesianGrid: () => null, XAxis: () => null, YAxis: () => null, Tooltip: () => null, ReferenceLine: () => null,
  };
});

const spec: ChartSpec = { id: "c", type: "line", title: "Trend", series: [{ key: "v", label: "V" }], data: [{ x: "a", v: 1 }, { x: "b", v: 2 }], x: "x" };

// jsdom has no stylesheet: emulate the vars by theme class.
function stubVars() {
  const real = window.getComputedStyle.bind(window);
  vi.spyOn(window, "getComputedStyle").mockImplementation((el: Element, pseudo?: string | null) => {
    const dark = document.documentElement.classList.contains("dark");
    const vars: Record<string, string> = {
      "--chart-s1": dark ? "rgb(127 163 181)" : "rgb(92 126 143)",
      "--c-surface": dark ? "21 21 31" : "255 255 255",
    };
    const base = real(el, pseudo);
    return new Proxy(base, {
      get(t, k) {
        if (k === "getPropertyValue") return (n: string) => vars[n] ?? t.getPropertyValue(n);
        const v = Reflect.get(t, k);
        return typeof v === "function" ? v.bind(t) : v;
      },
    });
  });
}

describe("chart theming", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    document.documentElement.classList.remove("dark");
    document.documentElement.removeAttribute("data-theme");
    window.localStorage.clear();
  });

  it("re-colours in place when the theme toggles", async () => {
    stubVars();
    let toggle = () => {};
    const Probe = () => { toggle = useTheme().toggle; return null; };
    const { getByTestId } = render(
      <ThemeProvider>
        <Probe />
        <ChartCard spec={spec}><LineAreaChart spec={spec} /></ChartCard>
      </ThemeProvider>,
    );
    const before = getByTestId("line");
    const stroke = before.getAttribute("data-stroke");
    act(() => toggle());
    await waitFor(() => expect(getByTestId("line").getAttribute("data-stroke")).not.toBe(stroke));
    expect(getByTestId("line")).toBe(before);
  });

  it("resolves the surface colour for exports", () => {
    stubVars();
    expect(surfaceColor()).toBe("rgb(255 255 255)");
  });
});
