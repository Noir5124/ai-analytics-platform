import { cloneElement } from "react";
import type { ReactElement } from "react";
import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { ChartSpec } from "../../lib/charts";
import { ChartRenderer } from "./ChartRenderer";

// jsdom has no layout, so ResponsiveContainer would render nothing: give its child a fixed size.
vi.mock("recharts", async (orig) => {
  const actual = await orig<typeof import("recharts")>();
  return {
    ...actual,
    ResponsiveContainer: ({ children }: { children: ReactElement }) => cloneElement(children, { width: 600, height: 300 } as object),
  };
});

const VALUE = [{ key: "value", label: "Value" }];
const bars = [{ label: "North", value: 120 }, { label: "South", value: 80 }, { label: "Other", value: 10 }];

const specs: Record<string, { spec: ChartSpec; selector: string }> = {
  area: {
    selector: ".recharts-area",
    spec: { id: "t", type: "area", title: "Revenue over time", x: "x", series: [{ key: "revenue", label: "revenue" }], data: [{ x: "2024-01", revenue: 1 }, { x: "2024-02", revenue: 3 }] },
  },
  line: {
    selector: ".recharts-line",
    spec: { id: "l", type: "line", title: "Two series", x: "x", series: [{ key: "a", label: "A" }, { key: "b", label: "B" }], data: [{ x: "1", a: 1, b: 2 }, { x: "2", a: 2, b: 1 }] },
  },
  hbar: { selector: ".recharts-bar-rectangle", spec: { id: "h", type: "hbar", title: "By region", series: VALUE, data: bars, unit: "currency" } },
  bar: { selector: ".recharts-bar-rectangle", spec: { id: "b", type: "bar", title: "Columns", series: VALUE, data: bars } },
  stacked_bar: {
    selector: ".recharts-bar-rectangle",
    spec: { id: "s", type: "stacked_bar", title: "Stacked", series: [{ key: "s0", label: "Red" }, { key: "s1", label: "Blue" }], data: [{ label: "a", s0: 1, s1: 2 }] },
  },
  donut: { selector: ".recharts-pie", spec: { id: "d", type: "donut", title: "Shares", series: VALUE, data: [{ label: "A", value: 3 }, { label: "B", value: 1 }] } },
  histogram: {
    selector: ".recharts-bar-rectangle",
    spec: { id: "hi", type: "histogram", title: "Dist", series: [{ key: "count", label: "Rows" }], data: [{ x0: 0, x1: 5, count: 4 }, { x0: 5, x1: 10, count: 9 }] },
  },
  box: {
    selector: "svg[aria-label^='Box plot']",
    spec: { id: "bx", type: "box", title: "Spread", series: [{ key: "box", label: "Spread" }], data: [{ min: 1, q1: 2, median: 3, q3: 4, max: 5, outliers: 2 }] },
  },
  scatter: {
    selector: ".recharts-scatter",
    spec: {
      id: "sc", type: "scatter", title: "y vs x", x: "x", y: "y", series: [{ key: "y", label: "y" }], contains_points: true,
      data: [{ x: 1, y: 2 }, { x: 2, y: 4 }, { x: 3, y: 5 }],
      annotations: [{ type: "linear_fit", slope: 1.5, intercept: 0.5, r: 0.98, n: 3 }],
    },
  },
  heatmap: {
    selector: "svg[aria-label='Correlations'] rect",
    spec: { id: "hm", type: "heatmap", title: "Correlations", x: "x", y: "y", series: [{ key: "value", label: "Correlation" }], data: [{ x: "a", y: "a", value: 1 }, { x: "b", y: "a", value: -0.4 }] },
  },
};

describe("ChartRenderer", () => {
  afterEach(() => vi.restoreAllMocks());

  it.each(Object.keys(specs))("renders a %s chart", (type) => {
    const { spec, selector } = specs[type];
    const { container } = render(<ChartRenderer spec={spec} />);
    expect(screen.getByRole("heading", { name: spec.title })).toBeInTheDocument();
    expect(container.querySelector(selector)).not.toBeNull();
  });

  it("shows a small notice for unknown chart types instead of crashing", () => {
    render(<ChartRenderer spec={{ id: "x", type: "radar", title: "Mystery", series: [], data: [{ a: 1 }] }} />);
    expect(screen.getByText("Chart type not supported")).toBeInTheDocument();
  });

  it("renders nothing for a spec without data", () => {
    const { container } = render(<ChartRenderer spec={{ id: "x", type: "hbar", title: "Empty", series: VALUE, data: [] }} />);
    expect(container).toBeEmptyDOMElement();
  });

  it("offers PNG and CSV downloads from the overflow menu", () => {
    render(<ChartRenderer spec={specs.hbar.spec} />);
    fireEvent.click(screen.getByRole("button", { name: "Options for By region" }));
    expect(screen.getByRole("menuitem", { name: /Download PNG/ })).toBeInTheDocument();
    expect(screen.getByRole("menuitem", { name: /Download CSV/ })).toBeInTheDocument();
    fireEvent.keyDown(document, { key: "Escape" });
    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
  });

  it("shows a notice instead of crashing when a chart throws while rendering", () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    const broken: ChartSpec = { id: "bad", type: "heatmap", title: "Broken chart", series: [], data: [{ x: "a" }] };
    render(
      <>
        <ChartRenderer spec={broken} />
        <ChartRenderer spec={specs.hbar.spec} />
      </>,
    );
    expect(screen.getByText("This chart couldn't be displayed")).toBeInTheDocument();
    expect(screen.getByText("Broken chart")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: specs.hbar.spec.title })).toBeInTheDocument(); // neighbours unaffected
  });

  it("labels box plot whisker ends as whiskers, not min and max", () => {
    const box: ChartSpec = {
      id: "b", type: "box", title: "Spread", series: VALUE,
      data: [{ min: 1, q1: 2, median: 3, q3: 4, max: 9, outliers: 2 }],
    };
    render(<ChartRenderer spec={box} />);
    expect(screen.getByText("Lower whisker")).toBeInTheDocument();
    expect(screen.getByText("Upper whisker")).toBeInTheDocument();
    expect(screen.queryByText("Min")).not.toBeInTheDocument();
    expect(screen.queryByText("Max")).not.toBeInTheDocument();
  });

  it("renders a donut with two categories of the same name without key warnings", () => {
    const logged = vi.spyOn(console, "error").mockImplementation(() => {});
    const donut: ChartSpec = {
      id: "d", type: "donut", title: "Parts", series: VALUE,
      data: [{ label: "Other", value: 5 }, { label: "Other", value: 3 }, { label: "A", value: 2 }],
    };
    render(<ChartRenderer spec={donut} />);
    expect(screen.getAllByText("Other")).toHaveLength(2);
    expect(logged).not.toHaveBeenCalled();
  });

  it("shows compact donut legend values with the exact value in a title", () => {
    const donut: ChartSpec = {
      id: "d", type: "donut", title: "Parts", unit: "currency", series: VALUE,
      data: [{ label: "A", value: 74724200 }, { label: "B", value: 1000 }],
    };
    render(<ChartRenderer spec={donut} />);
    const compact = screen.getByText(/74\.7M/);
    expect(compact.getAttribute("title")).toMatch(/74,724,200/);
    expect(screen.queryByText(/74,724,200/)).not.toBeInTheDocument();
  });

  it("draws heatmap values on dark cells with the theme colour, not a literal white", () => {
    const heat: ChartSpec = {
      id: "h", type: "heatmap", title: "Corr", series: [],
      data: [{ x: "a", y: "a", value: 1 }, { x: "b", y: "a", value: 0.1 }],
    };
    const { container } = render(<ChartRenderer spec={heat} />);
    expect(container.querySelector('text[fill="white"]')).toBeNull();
  });
});
