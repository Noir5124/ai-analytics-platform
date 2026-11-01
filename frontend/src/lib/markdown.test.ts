import { describe, expect, it } from "vitest";
import { parseInline, parseMarkdown } from "./markdown";

const text = (v: string) => ({ t: "text", v });

describe("parseInline", () => {
  it("parses strong, text and code", () => {
    expect(parseInline("**Revenue** rose `12.5%`")).toEqual([
      { t: "strong", c: [text("Revenue")] },
      text(" rose "),
      { t: "code", v: "12.5%" },
    ]);
  });

  it("parses emphasis with * and _, and strong with __", () => {
    expect(parseInline("*a* and _b_ and __c__")).toEqual([
      { t: "em", c: [text("a")] },
      text(" and "),
      { t: "em", c: [text("b")] },
      text(" and "),
      { t: "strong", c: [text("c")] },
    ]);
  });

  it("lets strong contain em, and keeps code literal inside", () => {
    expect(parseInline("**a *b* c**")).toEqual([{ t: "strong", c: [text("a "), { t: "em", c: [text("b")] }, text(" c")] }]);
    expect(parseInline("`**x**`")).toEqual([{ t: "code", v: "**x**" }]);
  });

  it("keeps unclosed and spaced markers literal", () => {
    expect(parseInline("**unclosed")).toEqual([text("**unclosed")]);
    expect(parseInline("`open")).toEqual([text("`open")]);
    expect(parseInline("snake_case_name")).toEqual([text("snake_case_name")]);
    expect(parseInline("2 * 3 * 4")).toEqual([text("2 * 3 * 4")]);
  });

  it("keeps links, images and HTML as text", () => {
    for (const s of ["<script>alert(1)</script>", "[x](javascript:alert(1))", "![i](http://x/y.png)", "<img src=x onerror=alert(1)>"]) {
      const out = parseInline(s);
      expect(out.every((n) => n.t === "text")).toBe(true);
      expect(out.map((n) => (n as { v: string }).v).join("")).toBe(s);
    }
  });

  it("parses a long hostile line in linear time", () => {
    for (const unit of ["**a ", "*a ", "_a", "`", "__ a", "* "]) {
      const src = unit.repeat(Math.ceil(5000 / unit.length)).slice(0, 5000);
      const t0 = performance.now();
      parseInline(src);
      expect(performance.now() - t0).toBeLessThan(50);
    }
  });
});

describe("parseMarkdown", () => {
  it("parses bullet lists with any bullet marker", () => {
    for (const src of ["* a\n* b", "- a\n- b", "+ a\n+ b"]) {
      expect(parseMarkdown(src)).toEqual([{ t: "ul", items: [[text("a")], [text("b")]] }]);
    }
  });

  it("parses ordered lists and keeps the start number", () => {
    expect(parseMarkdown("1. a\n2. b")).toEqual([{ t: "ol", start: 1, items: [[text("a")], [text("b")]] }]);
    expect(parseMarkdown("3. x")).toEqual([{ t: "ol", start: 3, items: [[text("x")]] }]);
  });

  it("splits paragraphs on blank lines and keeps single newlines as soft breaks", () => {
    expect(parseMarkdown("para one\n\npara two")).toEqual([
      { t: "p", c: [text("para one")] },
      { t: "p", c: [text("para two")] },
    ]);
    expect(parseMarkdown("line1\nline2")).toEqual([{ t: "p", c: [text("line1"), { t: "br" }, text("line2")] }]);
  });

  it("renders a paragraph followed by a list", () => {
    const out = parseMarkdown("**Revenue** rose:\n* up 12%\n* `EMEA` led");
    expect(out.map((b) => b.t)).toEqual(["p", "ul"]);
  });

  it("parses the real Gemini example", () => {
    const src = "* **Reduce package weight**: Lowering `package_weight_kg` from 287.6 to 139.63 yields 150.39 (90% range: 120.77 to 187.22).";
    const [b] = parseMarkdown(src);
    expect(b.t).toBe("ul");
    const item = (b as { items: unknown[][] }).items[0] as { t: string }[];
    expect(item.map((n) => n.t)).toEqual(["strong", "text", "code", "text"]);
  });

  it("turns headings into strong paragraphs and leaves other syntax literal", () => {
    expect(parseMarkdown("## Title")).toEqual([{ t: "p", c: [{ t: "strong", c: [text("Title")] }] }]);
    for (const s of ["<script>alert(1)</script>", "[x](javascript:alert(1))", "> quote", "| a | b |"]) {
      const [b] = parseMarkdown(s);
      expect(b.t).toBe("p");
      expect(JSON.stringify(b)).toContain(JSON.stringify(s).slice(1, -1));
    }
  });

  it("does not nest lists: an indented bullet stays literal text", () => {
    const out = parseMarkdown("* a\n  * b");
    expect(out.map((b) => b.t)).toEqual(["ul", "p"]);
  });

  it("returns nothing for empty input and survives a huge line", () => {
    expect(parseMarkdown("")).toEqual([]);
    const t0 = performance.now();
    parseMarkdown("**a ".repeat(1250));
    expect(performance.now() - t0).toBeLessThan(50);
  });
});
