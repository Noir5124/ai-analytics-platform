import { describe, expect, it } from "vitest";
import type { ChartSpec } from "../../lib/charts";
import { csvField, specToCsv } from "./exportChart";

const spec = (data: ChartSpec["data"]): ChartSpec => ({ id: "c", type: "hbar", title: "t", series: [], data });

describe("specToCsv", () => {
  it("writes a header and one line per row", () => {
    expect(specToCsv(spec([{ label: "North", value: 120.5 }, { label: "South", value: -3 }]))).toBe(
      "label,value\r\nNorth,120.5\r\nSouth,-3\r\n",
    );
  });

  it("uses the union of keys and leaves gaps empty", () => {
    expect(specToCsv(spec([{ a: 1 }, { b: 2 }]))).toBe("a,b\r\n1,\r\n,2\r\n");
  });

  it("quotes fields containing commas, quotes or newlines", () => {
    expect(csvField('Smith, "Jo"')).toBe('"Smith, ""Jo"""');
    expect(csvField("two\nlines")).toBe('"two\nlines"');
  });

  it("neutralises leading formula characters in text but keeps negative numbers", () => {
    expect(csvField("=SUM(A1)")).toBe("'=SUM(A1)");
    expect(csvField("+1")).toBe("'+1");
    expect(csvField("-cmd")).toBe("'-cmd");
    expect(csvField("@x")).toBe("'@x");
    expect(csvField(-5)).toBe("-5");
    expect(specToCsv(spec([{ label: "=1+1", value: 2 }]))).toContain("'=1+1");
  });
});

describe("withBackground", () => {
  it("adds a background rect filled with the given colour as the first child", async () => {
    const { withBackground } = await import("./exportChart");
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.appendChild(document.createElementNS("http://www.w3.org/2000/svg", "g"));
    withBackground(svg, "rgb(21 21 31)", 100, 50);
    const first = svg.firstElementChild as SVGRectElement;
    expect(first.tagName).toBe("rect");
    expect(first.getAttribute("fill")).toBe("rgb(21 21 31)");
    expect(svg.outerHTML).toContain("<rect");
  });
});
