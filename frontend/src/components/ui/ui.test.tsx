import { fireEvent, render, screen } from "@testing-library/react";
import { Trash2 } from "lucide-react";
import { describe, expect, it, vi } from "vitest";
import { Card } from "./Card";
import { Menu } from "./Menu";
import { PageHeader } from "./PageHeader";
import { SegmentedControl } from "./SegmentedControl";
import { StickyBar } from "./StickyBar";

describe("Card", () => {
  it("sets the category edge through a CSS variable, never a raw colour", () => {
    const { container } = render(<Card accent="money" lift>x</Card>);
    const el = container.firstElementChild as HTMLElement;
    expect(el.getAttribute("data-accent")).toBe("money");
    expect(el.style.getPropertyValue("--card-edge")).toBe("var(--cat-money)");
    expect(el.className).toContain("card-lift");
    const style = el.getAttribute("style") ?? "";
    expect(style).not.toContain("#");
    expect(style).not.toContain("rgb(");
  });
  it("defaults to the primary edge, no lift", () => {
    const { container } = render(<Card>x</Card>);
    const el = container.firstElementChild as HTMLElement;
    expect(el.getAttribute("data-accent")).toBe("primary");
    expect(el.className).not.toContain("card-lift");
  });
});

describe("Menu", () => {
  const setup = (onSelect = vi.fn()) => {
    render(
      <Menu
        label="Options"
        trigger={<span>Open</span>}
        items={[
          { id: "a", label: "First", onSelect },
          { id: "b", label: "Delete", icon: Trash2, tone: "danger", onSelect: vi.fn(), separatorBefore: true },
        ]}
      />,
    );
    return onSelect;
  };
  it("opens, moves with arrows, closes on Escape and refocuses the trigger", () => {
    setup();
    const trigger = screen.getByRole("button", { name: "Options" });
    expect(trigger.getAttribute("aria-haspopup")).toBe("menu");
    fireEvent.click(trigger);
    expect(trigger.getAttribute("aria-expanded")).toBe("true");
    const items = screen.getAllByRole("menuitem");
    expect(document.activeElement).toBe(items[0]);
    fireEvent.keyDown(items[0], { key: "ArrowDown" });
    expect(document.activeElement).toBe(items[1]);
    expect(items[1].className).toContain("text-danger");
    fireEvent.keyDown(items[1], { key: "Escape" });
    expect(screen.queryByRole("menu")).toBeNull();
    expect(document.activeElement).toBe(trigger);
  });
  it("calls onSelect once and closes", () => {
    const onSelect = setup();
    fireEvent.click(screen.getByRole("button", { name: "Options" }));
    fireEvent.click(screen.getAllByRole("menuitem")[0]);
    expect(onSelect).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole("menu")).toBeNull();
  });
  it("closes on outside click", () => {
    setup();
    fireEvent.click(screen.getByRole("button", { name: "Options" }));
    fireEvent.mouseDown(document.body);
    expect(screen.queryByRole("menu")).toBeNull();
  });
});

describe("PageHeader", () => {
  it("keeps title and actions in one flex row", () => {
    render(<PageHeader title="Datasets" description="Your files" actions={<button>Add</button>} />);
    const h1 = screen.getByRole("heading", { level: 1, name: "Datasets" });
    const actions = screen.getByRole("button", { name: "Add" }).parentElement as HTMLElement;
    const row = actions.parentElement as HTMLElement;
    expect(row.className).toContain("flex");
    expect(row.contains(h1)).toBe(true);
    expect(actions.contains(h1)).toBe(false);
  });
});

describe("StickyBar and SegmentedControl", () => {
  it("labels the sticky region", () => {
    render(<StickyBar>hi</StickyBar>);
    expect(screen.getByRole("region", { name: "Actions" })).toBeTruthy();
  });
  it("is a radiogroup with arrow-key selection", () => {
    const onChange = vi.fn();
    render(<SegmentedControl label="View" value="a" onChange={onChange} options={[{ value: "a", label: "A" }, { value: "b", label: "B" }]} />);
    expect(screen.getByRole("radiogroup", { name: "View" })).toBeTruthy();
    fireEvent.keyDown(screen.getByRole("radio", { name: "A" }), { key: "ArrowRight" });
    expect(onChange).toHaveBeenCalledWith("b");
  });
});
