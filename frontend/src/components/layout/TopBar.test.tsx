import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { PaletteProvider } from "../palette/PaletteProvider";
import { CommandPalette } from "../palette/CommandPalette";
import { ThemeProvider } from "../../theme/ThemeProvider";
import { TopBar } from "./TopBar";

vi.mock("../../lib/runs", async (orig) => ({ ...(await orig<typeof import("../../lib/runs")>()), useRecentRuns: () => ({ data: [] }) }));
vi.mock("../../auth/AuthProvider", () => ({
  useAuth: () => ({ user: { id: "1", email: "a@b.co", full_name: "Ada Lovelace", created_at: "" }, logout: vi.fn() }),
}));

const future = { v7_startTransition: true, v7_relativeSplatPath: true } as const;

function setup(path = "/datasets") {
  return render(
    <ThemeProvider>
      <QueryClientProvider client={new QueryClient()}>
        <MemoryRouter initialEntries={[path]} future={future}>
          <PaletteProvider>
            <TopBar />
            <CommandPalette />
          </PaletteProvider>
        </MemoryRouter>
      </QueryClientProvider>
    </ThemeProvider>,
  );
}

describe("TopBar", () => {
  it("shows the search trigger with the shortcut, theme toggle and account menu", () => {
    setup();
    const trigger = screen.getByRole("button", { name: "Search or jump to" });
    expect(trigger).toHaveTextContent("Search or jump to");
    expect(trigger).toHaveTextContent(/(Ctrl|Cmd) K/);
    expect(screen.getByRole("button", { name: /switch to (dark|light) theme/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Account menu" })).toBeInTheDocument();
  });

  it("opens the palette from the trigger", () => {
    setup();
    fireEvent.click(screen.getByRole("button", { name: "Search or jump to" }));
    expect(screen.getByRole("dialog")).toBeInTheDocument();
  });

  it("toggles the theme and flips the label", () => {
    setup();
    const before = screen.getByRole("button", { name: /switch to (dark|light) theme/i }).getAttribute("aria-label");
    fireEvent.click(screen.getByRole("button", { name: /switch to (dark|light) theme/i }));
    expect(screen.getByRole("button", { name: /switch to (dark|light) theme/i }).getAttribute("aria-label")).not.toBe(before);
  });

  it("marks the last breadcrumb as the current page", () => {
    setup("/datasets");
    expect(screen.getByText("Datasets")).toHaveAttribute("aria-current", "page");
  });
});
