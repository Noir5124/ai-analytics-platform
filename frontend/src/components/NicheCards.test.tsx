import "@testing-library/jest-dom/vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { describe, expect, it } from "vitest";
import { NicheCards } from "./NicheCards";

function Harness({ initial = [] as string[] }) {
  const [value, setValue] = useState<string[]>(initial);
  return <NicheCards value={value} onChange={setValue} />;
}

const card = (name: RegExp) => screen.getByRole("checkbox", { name });

describe("NicheCards", () => {
  it("selects up to 3 niches", () => {
    render(<Harness />);
    fireEvent.click(card(/Sales/));
    fireEvent.click(card(/Finance/));
    fireEvent.click(card(/Marketing/));
    expect(card(/Sales/)).toHaveAttribute("aria-checked", "true");
    expect(card(/Finance/)).toHaveAttribute("aria-checked", "true");
    expect(card(/Marketing/)).toHaveAttribute("aria-checked", "true");
  });

  it("blocks a 4th selection with a hint", () => {
    render(<Harness initial={["sales_retail", "finance", "marketing"]} />);
    expect(screen.queryByText("Pick up to 3 niches")).not.toBeInTheDocument();
    fireEvent.click(card(/HR/));
    expect(card(/HR/)).toHaveAttribute("aria-checked", "false");
    expect(screen.getByText("Pick up to 3 niches")).toBeInTheDocument();
  });

  it("shows the Primary badge on the first pick and promotes the next on deselect", () => {
    render(<Harness />);
    fireEvent.click(card(/Finance/));
    fireEvent.click(card(/Marketing/));
    expect(card(/Finance/)).toHaveTextContent("Primary");
    expect(card(/Marketing/)).not.toHaveTextContent("Primary");
    fireEvent.click(card(/Finance/));
    expect(card(/Marketing/)).toHaveTextContent("Primary");
    expect(screen.getAllByText("Primary")).toHaveLength(1);
  });
});
