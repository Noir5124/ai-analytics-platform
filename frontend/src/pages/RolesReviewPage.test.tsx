import "@testing-library/jest-dom/vitest";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ToastProvider } from "../components/ui/Toast";
import RolesReviewPage from "./RolesReviewPage";

const api = vi.hoisted(() => ({ updateRoles: vi.fn() }));

const col = (over: object) => ({
  type: "numeric",
  role: null,
  usage: "measure",
  confidence: 0.5,
  missing_pct: 0,
  unique_count: 5,
  sample_values: ["1"],
  source: "auto",
  ...over,
});
const dataset = {
  id: "d1",
  original_name: "orders.csv",
  niches: ["sales_retail"],
  row_count: 10,
  col_count: 2,
  profile: { columns: { amount: col({ role: "revenue", usage: "kpi_role", confidence: 0.9 }), note: col({}) }, capabilities: null },
};

vi.mock("../lib/datasets", async (orig) => ({
  ...(await orig<typeof import("../lib/datasets")>()),
  getDataset: async () => dataset,
  getPreview: async () => ({ columns: ["amount", "note"], rows: [[1, 2]] }),
  updateRoles: api.updateRoles,
}));
vi.mock("../lib/chat", async (orig) => ({
  ...(await orig<typeof import("../lib/chat")>()),
  getChatStatus: async () => ({ configured: true, provider: "gemini", model: "m", reason: null }),
}));

const renderPage = () =>
  render(
    <MemoryRouter initialEntries={["/datasets/d1/roles"]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
      <ToastProvider>
        <Routes>
          <Route path="/datasets/:id/roles" element={<RolesReviewPage />} />
        </Routes>
      </ToastProvider>
    </MemoryRouter>,
  );

beforeEach(() => api.updateRoles.mockReset());

describe("RolesReviewPage actions", () => {
  it("has no sticky bar until a role changes; header Save is disabled and Continue is offered", async () => {
    renderPage();
    await screen.findByRole("heading", { name: "Review column roles" });
    expect(screen.queryByRole("region", { name: "Actions" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Save roles" })).toBeDisabled();
    expect(screen.getByRole("link", { name: "Continue" })).toBeInTheDocument();
  });

  it("shows the change count, Discard and Save roles after an edit", async () => {
    renderPage();
    fireEvent.change(await screen.findByLabelText("Role for note"), { target: { value: "quantity" } });
    const bar = screen.getByRole("region", { name: "Actions" });
    expect(bar).toHaveTextContent("1 change");
    expect(within(bar).getByRole("button", { name: "Save roles" })).toBeEnabled();
    fireEvent.click(within(bar).getByRole("button", { name: "Discard" }));
    expect(screen.queryByRole("region", { name: "Actions" })).not.toBeInTheDocument();
    expect(screen.getByLabelText("Role for note")).toHaveValue("");
  });

  it("puts Suggest roles in the Detected roles section header", async () => {
    renderPage();
    const button = await screen.findByRole("button", { name: /Suggest roles/ });
    const header = screen.getByRole("heading", { name: "Detected roles" }).closest("div")!.parentElement!;
    expect(header).toContainElement(button);
  });
});
