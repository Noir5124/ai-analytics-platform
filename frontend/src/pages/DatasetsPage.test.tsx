import "@testing-library/jest-dom/vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { ToastProvider } from "../components/ui/Toast";
import DatasetsPage from "./DatasetsPage";

vi.mock("../lib/datasets", async (orig) => ({
  ...(await orig<typeof import("../lib/datasets")>()),
  listDatasets: async () => [
    { id: "d1", original_name: "orders.csv", niches: ["sales_retail"], row_count: 10, col_count: 3, size_bytes: 1000, created_at: new Date().toISOString() },
  ],
}));

const renderPage = () =>
  render(
    <MemoryRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
      <ToastProvider>
        <DatasetsPage />
      </ToastProvider>
    </MemoryRouter>,
  );

describe("DatasetsPage row actions", () => {
  it("links the row by name and keeps delete inside an overflow menu", async () => {
    renderPage();
    const link = await screen.findByRole("link", { name: "Open orders.csv" });
    expect(link).toHaveAttribute("href", "/datasets/d1/roles");
    expect(screen.queryByRole("button", { name: /^Delete/ })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "More actions for orders.csv" }));
    fireEvent.click(screen.getByRole("menuitem", { name: "Delete dataset..." }));
    expect(screen.getByRole("dialog")).toHaveTextContent("Delete dataset?");
  });
});
