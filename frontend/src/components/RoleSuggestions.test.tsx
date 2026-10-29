import "@testing-library/jest-dom/vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { RoleSuggestions } from "./RoleSuggestions";

const api = vi.hoisted(() => ({ getChatStatus: vi.fn(), suggestRoles: vi.fn() }));
vi.mock("../lib/chat", async (orig) => ({ ...(await orig<typeof import("../lib/chat")>()), getChatStatus: api.getChatStatus }));
vi.mock("../lib/datasets", async (orig) => ({ ...(await orig<typeof import("../lib/datasets")>()), suggestRoles: api.suggestRoles }));

const items = [
  { column: "ship_cost", role: "cost", reason: "Name suggests a cost." },
  { column: "qty", role: "quantity", reason: "Counts of units." },
];

describe("RoleSuggestions", () => {
  beforeEach(() => {
    Object.values(api).forEach((f) => f.mockReset());
    api.getChatStatus.mockResolvedValue({ configured: true, provider: "gemini", model: "m", reason: null });
    api.suggestRoles.mockResolvedValue({ suggestions: items, provider: "gemini" });
  });

  const open = async () => {
    fireEvent.click(await screen.findByRole("button", { name: "Suggest roles with AI" }));
  };

  it("hidden when not configured", async () => {
    api.getChatStatus.mockResolvedValue({ configured: false, provider: null, model: null, reason: "x" });
    render(<RoleSuggestions datasetId="d1" onAccept={vi.fn()} />);
    await waitFor(() => expect(api.getChatStatus).toHaveBeenCalled());
    expect(screen.queryByRole("button", { name: "Suggest roles with AI" })).not.toBeInTheDocument();
  });

  it("accept fills override without saving", async () => {
    const onAccept = vi.fn();
    const patch = vi.fn();
    vi.stubGlobal("fetch", patch);
    render(<RoleSuggestions datasetId="d1" onAccept={onAccept} />);
    await open();
    expect(await screen.findByText("ship_cost")).toBeInTheDocument();
    expect(screen.getByText("Name suggests a cost.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Accept ship_cost" }));
    expect(onAccept).toHaveBeenCalledWith("ship_cost", "cost");
    expect(screen.queryByText("ship_cost")).not.toBeInTheDocument();
    expect(patch).not.toHaveBeenCalled();
    vi.unstubAllGlobals();
  });

  it("dismiss removes row", async () => {
    const onAccept = vi.fn();
    render(<RoleSuggestions datasetId="d1" onAccept={onAccept} />);
    await open();
    fireEvent.click(await screen.findByRole("button", { name: "Dismiss qty" }));
    expect(screen.queryByText("qty")).not.toBeInTheDocument();
    expect(screen.getByText("ship_cost")).toBeInTheDocument();
    expect(onAccept).not.toHaveBeenCalled();
  });

  it("empty state", async () => {
    api.suggestRoles.mockResolvedValue({ suggestions: [], provider: "gemini" });
    render(<RoleSuggestions datasetId="d1" onAccept={vi.fn()} />);
    await open();
    expect(await screen.findByText("No suggestions: the remaining columns don't match a known role.")).toBeInTheDocument();
  });

  it("shows one inline error line", async () => {
    api.suggestRoles.mockRejectedValue(new Error("boom"));
    render(<RoleSuggestions datasetId="d1" onAccept={vi.fn()} />);
    await open();
    expect(await screen.findByText("Couldn't get suggestions. Please try again.")).toBeInTheDocument();
  });
});
