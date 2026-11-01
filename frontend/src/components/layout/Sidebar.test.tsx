import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AppShell } from "./AppShell";
import { ThemeProvider } from "../../theme/ThemeProvider";
import { Sidebar } from "./Sidebar";
import type { RunSummary } from "../../lib/runs";

vi.mock("../../lib/runs", async (orig) => ({
  ...(await orig<typeof import("../../lib/runs")>()),
  useRecentRuns: () => ({ data: [] }),
}));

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
    <ThemeProvider>
      <QueryClientProvider client={new QueryClient()}>
        <MemoryRouter initialEntries={[path]} future={future}>
          <AppShell />
        </MemoryRouter>
      </QueryClientProvider>
    </ThemeProvider>,
  );
}

describe("Sidebar", () => {
  beforeEach(() => {
    localStorage.clear();
  });

  it("collapses on toggle, hides labels, keeps icon titles and persists state", () => {
    renderShell();
    expect(screen.getByText("New analysis")).toBeInTheDocument();
    const toggle = screen.getByRole("button", { name: /collapse sidebar/i });
    expect(toggle).toHaveAttribute("aria-expanded", "true");

    fireEvent.click(toggle);

    expect(screen.queryByText("New analysis")).not.toBeInTheDocument();
    expect(screen.getByTitle("New analysis")).toBeInTheDocument();
    expect(screen.getByTitle("Datasets")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /expand sidebar/i })).toHaveAttribute("aria-expanded", "false");
    expect(localStorage.getItem("sidebar:collapsed")).toBe("true");
  });

  it("restores the collapsed state from localStorage", () => {
    localStorage.setItem("sidebar:collapsed", "true");
    renderShell();
    expect(screen.queryByText("New analysis")).not.toBeInTheDocument();
  });

  it("marks the active route with aria-current=page", () => {
    renderShell("/datasets");
    expect(screen.getByRole("link", { name: "Datasets" })).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("link", { name: "New analysis" })).not.toHaveAttribute("aria-current");
  });

  it("keeps Log out out of the sidebar and puts it in the account menu", () => {
    renderShell();
    const sidebar = screen.getByRole("complementary");
    expect(within(sidebar).queryByText("Log out")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Account menu" }));
    expect(screen.getByRole("menuitem", { name: "Log out" })).toBeInTheDocument();
  });

  it("shows the Recent runs empty state when expanded", () => {
    render(
      <MemoryRouter future={future}>
        <Sidebar collapsed={false} onToggle={() => undefined} />
      </MemoryRouter>,
    );
    expect(screen.getByText("Recent runs")).toBeInTheDocument();
    expect(screen.getByText("No analyses yet")).toBeInTheDocument();
  });

  it("lists recent runs with status dots, niche, links and highlights the active one", () => {
    const runs: RunSummary[] = [
      { id: "r1", dataset_id: "d1", dataset_name: "orders.csv", niches: ["finance", "marketing"], status: "running", progress: 40, created_at: new Date().toISOString(), finished_at: null },
      { id: "r2", dataset_id: "d2", dataset_name: "hr.xlsx", niches: ["hr_employee"], status: "done", progress: 100, created_at: new Date().toISOString(), finished_at: null },
    ];
    render(
      <MemoryRouter initialEntries={["/runs/r2"]} future={future}>
        <Sidebar collapsed={false} onToggle={() => undefined} recentRuns={runs} />
      </MemoryRouter>,
    );
    expect(screen.queryByText("No analyses yet")).not.toBeInTheDocument();
    const first = screen.getByRole("link", { name: /orders\.csv/ });
    expect(first).toHaveAttribute("href", "/runs/r1");
    expect(first).toHaveTextContent("Finance");
    expect(first).not.toHaveAttribute("aria-current");
    expect(screen.getByLabelText("Status: running")).toBeInTheDocument();
    expect(screen.getByLabelText("Status: done")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /hr\.xlsx/ })).toHaveAttribute("aria-current", "page");
    // the dot is emphasised (larger, white ring) only on the highlighted item
    expect(screen.getByLabelText("Status: done").className).toMatch(/ring-surface/);
    expect(screen.getByLabelText("Status: running").className).not.toMatch(/ring-surface/);
  });

  it("disables the Chat item with a tooltip when there is no finished run", () => {
    render(
      <MemoryRouter future={future}>
        <Sidebar collapsed={false} onToggle={() => undefined} />
      </MemoryRouter>,
    );
    const chat = screen.getByTitle("Run an analysis first");
    expect(chat).toHaveAttribute("aria-disabled", "true");
    expect(screen.queryByRole("link", { name: "Chat" })).not.toBeInTheDocument();
  });

  it("links Chat to the newest finished run with ?chat=1", () => {
    const at = new Date().toISOString();
    const runs: RunSummary[] = [
      { id: "r1", dataset_id: "d1", dataset_name: "a.csv", niches: ["finance"], status: "running", progress: 40, created_at: at, finished_at: null },
      { id: "r2", dataset_id: "d2", dataset_name: "b.csv", niches: ["finance"], status: "done", progress: 100, created_at: at, finished_at: at },
      { id: "r3", dataset_id: "d3", dataset_name: "c.csv", niches: ["finance"], status: "done", progress: 100, created_at: at, finished_at: at },
    ];
    render(
      <MemoryRouter future={future}>
        <Sidebar collapsed={false} onToggle={() => undefined} recentRuns={runs} />
      </MemoryRouter>,
    );
    expect(screen.getByRole("link", { name: "Chat" })).toHaveAttribute("href", "/runs/r2?chat=1");
  });
});
