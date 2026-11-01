import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { Markdown } from "./Markdown";

describe("Markdown", () => {
  it("renders hostile input as text only", () => {
    for (const s of ["<script>alert(1)</script>", "[x](javascript:alert(1))", "![i](http://x/y.png)", "<img src=x onerror=alert(1)>", "<a href=\"javascript:1\">x</a>"]) {
      const { container, unmount } = render(<Markdown text={s} />);
      expect(container.querySelector("script, a, img, iframe")).toBeNull();
      expect(container.textContent).toBe(s);
      unmount();
    }
  });

  it("renders bold, code, lists and paragraphs as elements", () => {
    const { container } = render(<Markdown text={"**bold** and `code`\n\n* one\n* two\n\n1. first"} />);
    expect(container.querySelector("strong")?.textContent).toBe("bold");
    expect(container.querySelector("code")?.textContent).toBe("code");
    expect(container.querySelectorAll("ul > li")).toHaveLength(2);
    expect(container.querySelectorAll("ol > li")).toHaveLength(1);
    expect(container.querySelectorAll("p").length).toBeGreaterThanOrEqual(1);
  });
});
