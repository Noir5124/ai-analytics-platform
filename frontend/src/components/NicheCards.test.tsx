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

  it("selecting Other clears the others, and picking another niche clears Other", () => {
    render(<Harness initial={["sales_retail", "finance"]} />);
    fireEvent.click(card(/Other/));
    expect(card(/Other/)).toHaveAttribute("aria-checked", "true");
    expect(card(/Sales/)).toHaveAttribute("aria-checked", "false");
    expect(card(/Finance/)).toHaveAttribute("aria-checked", "false");
    fireEvent.click(card(/Marketing/));
    expect(card(/Marketing/)).toHaveAttribute("aria-checked", "true");
    expect(card(/Other/)).toHaveAttribute("aria-checked", "false");
    expect(screen.getByText(/Other is used on its own/)).toBeInTheDocument();
  });
});

describe("NicheCards supply chain", () => {
  it("shows the supply chain card (8 cards incl. Other) and selects it", () => {
    render(<Harness />);
    expect(screen.getAllByRole("checkbox")).toHaveLength(8);
    fireEvent.click(card(/Supply Chain/));
    expect(card(/Supply Chain/)).toHaveAttribute("aria-checked", "true");
  });
});
