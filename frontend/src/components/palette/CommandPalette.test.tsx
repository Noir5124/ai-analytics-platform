import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { ThemeProvider } from "../../theme/ThemeProvider";
import { CommandPalette } from "./CommandPalette";
import { PaletteProvider } from "./PaletteProvider";

const navigate = vi.fn();
vi.mock("react-router-dom", async (orig) => ({ ...(await orig<typeof import("react-router-dom")>()), useNavigate: () => navigate }));
vi.mock("../../lib/runs", async (orig) => ({ ...(await orig<typeof import("../../lib/runs")>()), useRecentRuns: () => ({ data: [] }) }));
vi.mock("../../auth/AuthProvider", () => ({ useAuth: () => ({ logout: vi.fn() }) }));

const future = { v7_startTransition: true, v7_relativeSplatPath: true } as const;

function setup(extra?: React.ReactNode) {
  return render(
    <ThemeProvider>
      <MemoryRouter future={future}>
        <PaletteProvider>
          <button>outside</button>
          {extra}
          <CommandPalette />
        </PaletteProvider>
      </MemoryRouter>
    </ThemeProvider>,
  );
}

const openPalette = () => fireEvent.keyDown(document, { key: "k", ctrlKey: true });

describe("CommandPalette", () => {
  it.each([{ ctrlKey: true }, { metaKey: true }])("opens with %o", (mod) => {
    setup();
    expect(screen.queryByRole("dialog")).toBeNull();
    fireEvent.keyDown(document, { key: "k", ...mod });
    expect(screen.getByRole("dialog")).toHaveAttribute("aria-modal", "true");
    const input = screen.getByRole("combobox");
    expect(input).toHaveAttribute("aria-expanded", "true");
    expect(input).toHaveAttribute("aria-controls", screen.getByRole("listbox").id);
  });

  it("opens even when typing inside another input", () => {
    setup(<input aria-label="other" />);
    fireEvent.keyDown(screen.getByLabelText("other"), { key: "k", ctrlKey: true });
    expect(screen.getByRole("dialog")).toBeInTheDocument();
  });

  it("moves the active descendant and runs the active command on Enter", () => {
    navigate.mockClear();
    setup();
    openPalette();
    const input = screen.getByRole("combobox");
    const first = input.getAttribute("aria-activedescendant");
    fireEvent.keyDown(input, { key: "ArrowDown" });
    const second = input.getAttribute("aria-activedescendant");
    expect(second).not.toBe(first);
    expect(document.getElementById(second!)).toHaveAttribute("aria-selected", "true");
    fireEvent.keyDown(input, { key: "Enter" });
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(navigate).toHaveBeenCalledWith("/datasets");
  });

  it("ignores Enter during IME composition", () => {
    setup();
    openPalette();
    fireEvent.keyDown(screen.getByRole("combobox"), { key: "Enter", isComposing: true });
    expect(screen.getByRole("dialog")).toBeInTheDocument();
  });

  it("closes on Escape and restores focus", () => {
    setup();
    const outside = screen.getByText("outside");
    outside.focus();
    openPalette();
    expect(screen.getByRole("combobox")).toHaveFocus();
    fireEvent.keyDown(screen.getByRole("combobox"), { key: "Escape" });
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(outside).toHaveFocus();
  });

  it("keeps focus inside on Tab", () => {
    setup();
    openPalette();
    const input = screen.getByRole("combobox");
    fireEvent.keyDown(input, { key: "Tab" });
    expect(input).toHaveFocus();
  });

  it("shows No results", () => {
    setup();
    openPalette();
    fireEvent.change(screen.getByRole("combobox"), { target: { value: "zzz" } });
    expect(screen.getByText("No results")).toBeInTheDocument();
    expect(screen.getByRole("combobox")).toHaveAttribute("aria-expanded", "false");
  });

  it("hides the assistant action off a run page", () => {
    setup();
    openPalette();
    expect(screen.queryByText("Ask the assistant")).toBeNull();
  });
});
