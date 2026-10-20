import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AppShell } from "./AppShell";
import { Sidebar } from "./Sidebar";

vi.mock("../../auth/AuthProvider", () => ({
  useAuth: () => ({
    user: { id: "1", email: "a@b.co", full_name: "Ada Lovelace", created_at: "" },
    status: "authenticated",
    login: vi.fn(),
    register: vi.fn(),
    logout: vi.fn(),
  }),
}));

const future = { v7_startTransition: true, v7_relativeSplatPath: true } as const;

function renderShell(path = "/datasets") {
  return render(
    <MemoryRouter initialEntries={[path]} future={future}>
      <AppShell />
    </MemoryRouter>,
  );
}

describe("Sidebar", () => {
  beforeEach(() => {
    localStorage.clear();
  });

  it("collapses on toggle, hides labels, keeps icon titles and persists state", () => {
    renderShell();
    expect(screen.getByText("New Analysis")).toBeInTheDocument();
    const toggle = screen.getByRole("button", { name: /collapse sidebar/i });
    expect(toggle).toHaveAttribute("aria-expanded", "true");

    fireEvent.click(toggle);

    expect(screen.queryByText("New Analysis")).not.toBeInTheDocument();
    expect(screen.getByTitle("New Analysis")).toBeInTheDocument();
    expect(screen.getByTitle("Datasets")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /expand sidebar/i })).toHaveAttribute("aria-expanded", "false");
    expect(localStorage.getItem("sidebar:collapsed")).toBe("true");
  });

  it("restores the collapsed state from localStorage", () => {
    localStorage.setItem("sidebar:collapsed", "true");
    renderShell();
    expect(screen.queryByText("New Analysis")).not.toBeInTheDocument();
  });

  it("marks the active route with aria-current=page", () => {
    renderShell("/datasets");
    expect(screen.getByRole("link", { name: "Datasets" })).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("link", { name: "New Analysis" })).not.toHaveAttribute("aria-current");
  });

  it("shows the Recent Runs empty state when expanded", () => {
    render(
      <MemoryRouter future={future}>
        <Sidebar collapsed={false} onToggle={() => undefined} />
      </MemoryRouter>,
    );
    expect(screen.getByText("Recent Runs")).toBeInTheDocument();
    expect(screen.getByText("No analyses yet")).toBeInTheDocument();
  });
});
