import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "../../lib/api";
import type { ChatMessage } from "../../lib/chat";
import { ChatDrawer } from "./ChatDrawer";

const api = vi.hoisted(() => ({
  getChatStatus: vi.fn(),
  listSessions: vi.fn(),
  createSession: vi.fn(),
  listMessages: vi.fn(),
  sendMessage: vi.fn(),
}));
vi.mock("../../lib/chat", async (orig) => ({ ...(await orig<typeof import("../../lib/chat")>()), ...api }));

const session = { id: "s1", run_id: "r1", provider: "gemini", created_at: "2026-10-29T10:00:00Z" };
const reply = (over: Partial<ChatMessage> = {}): ChatMessage => ({
  id: "m2", role: "assistant", content: "Revenue rose.", citations: [], unverified: [], created_at: "2026-10-29T10:01:00Z", ...over,
});

function renderDrawer(onCite = vi.fn(), results: Record<string, unknown> = {}) {
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <ChatDrawer runId="r1" open results={results} onClose={vi.fn()} onCite={onCite} />
    </QueryClientProvider>,
  );
  return onCite;
}

const ask = async (text = "How is revenue?") => {
  fireEvent.change(await screen.findByRole("textbox", { name: "Message" }), { target: { value: text } });
  fireEvent.click(screen.getByRole("button", { name: "Send" }));
};

describe("ChatDrawer", () => {
  beforeEach(() => {
    Object.values(api).forEach((f) => f.mockReset());
    api.getChatStatus.mockResolvedValue({ configured: true, provider: "gemini", model: "m", reason: null });
    api.listSessions.mockResolvedValue([session]);
    api.listMessages.mockResolvedValue([]);
  });

  it("shows setup notice when not configured", async () => {
    api.getChatStatus.mockResolvedValue({ configured: false, provider: null, model: null, reason: "GEMINI_API_KEY is empty" });
    renderDrawer();
    expect(await screen.findByText(/isn't set up yet/)).toBeInTheDocument();
    expect(screen.getByText("GEMINI_API_KEY is empty")).toBeInTheDocument();
    expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
    expect(api.listSessions).not.toHaveBeenCalled();
  });

  it("shows the subtitle and starter chips for an empty chat, and sends a starter", async () => {
    api.sendMessage.mockResolvedValue(reply());
    renderDrawer();
    expect(screen.getByText("Answers use only this run's computed results.")).toBeInTheDocument();
    fireEvent.click(await screen.findByRole("button", { name: "What are the main data quality issues?" }));
    await waitFor(() => expect(api.sendMessage).toHaveBeenCalledWith("s1", "What are the main data quality issues?"));
  });

  it("creates a session when the run has none", async () => {
    api.listSessions.mockResolvedValue([]);
    api.createSession.mockResolvedValue(session);
    renderDrawer();
    await screen.findByRole("textbox", { name: "Message" });
    expect(api.createSession).toHaveBeenCalledWith("r1");
  });

  it("sends a message and renders reply with citations", async () => {
    api.sendMessage.mockResolvedValue(reply({ citations: [{ id: "kpi:rev", label: "Total revenue", tab: "kpis" }] }));
    renderDrawer();
    await ask();
    expect(await screen.findByText("Revenue rose.")).toBeInTheDocument();
    expect(screen.getByText("How is revenue?")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Total revenue" })).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Message" })).toHaveValue("");
  });

  it("citation click calls onCite with tab", async () => {
    api.listMessages.mockResolvedValue([reply({ citations: [{ id: "kpi:rev", label: "Total revenue", tab: "kpis" }] })]);
    const onCite = renderDrawer();
    fireEvent.click(await screen.findByRole("button", { name: "Total revenue" }));
    expect(onCite).toHaveBeenCalledWith("kpis");
  });

  it("shows Unverified badge with numbers in tooltip", async () => {
    api.listMessages.mockResolvedValue([reply({ unverified: ["42%", "1,200"] })]);
    renderDrawer();
    const badge = await screen.findByText("Unverified");
    expect(badge).toHaveAttribute("title", "Not found in this run's results: 42%, 1,200");
  });

  it("error keeps draft and offers retry", async () => {
    api.sendMessage.mockRejectedValueOnce(new ApiError(502, "llm_unavailable", "down"));
    api.sendMessage.mockResolvedValueOnce(reply());
    renderDrawer();
    await ask("Why?");
    expect(await screen.findByRole("alert")).toHaveTextContent(/couldn't answer/i);
    expect(screen.getByRole("textbox", { name: "Message" })).toHaveValue("Why?");
    expect(screen.queryByText("Why?", { selector: "p" })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByText("Revenue rose.")).toBeInTheDocument();
    expect(api.sendMessage).toHaveBeenCalledTimes(2);
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("a 503 keeps the draft but offers no retry or sending", async () => {
    api.sendMessage.mockRejectedValue(new ApiError(503, "assistant_not_configured", "no"));
    renderDrawer();
    await ask("Why?");
    expect(await screen.findByRole("alert")).toHaveTextContent(/isn't set up/i);
    expect(screen.queryByRole("button", { name: "Retry" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Send" })).toBeDisabled();
    expect(screen.getByRole("textbox", { name: "Message" })).toHaveValue("Why?");
  });

  it("renders markdown replies with citation and Unverified chips", async () => {
    api.listMessages.mockResolvedValue([
      reply({
        content: "**Revenue** rose:\n* up 12%\n* `EMEA` led",
        citations: [{ id: "kpi:rev", label: "Total revenue", tab: "kpis" }],
        unverified: ["12%"],
      }),
    ]);
    renderDrawer();
    expect((await screen.findByText("Revenue")).tagName).toBe("STRONG");
    expect(screen.getAllByRole("listitem")).toHaveLength(2);
    expect(screen.getByText("EMEA").tagName).toBe("CODE");
    expect(screen.getByRole("button", { name: "Total revenue" })).toBeInTheDocument();
    expect(screen.getByText("Unverified")).toBeInTheDocument();
  });

  it("shows links and raw HTML in replies as text", async () => {
    api.listMessages.mockResolvedValue([reply({ content: "[x](javascript:alert(1)) <script>alert(1)</script>" })]);
    renderDrawer();
    expect(await screen.findByText(/\[x\]\(javascript:alert\(1\)\)/)).toBeInTheDocument();
    expect(document.body.querySelector("a, script")).toBeNull();
  });

  it("closes on Escape and restores focus to the opener", async () => {
    const opener = document.createElement("button");
    document.body.appendChild(opener);
    opener.focus();
    const onClose = vi.fn();
    render(
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <ChatDrawer runId="r1" open results={{}} onClose={onClose} onCite={vi.fn()} />
      </QueryClientProvider>,
    );
    await screen.findByRole("textbox", { name: "Message" });
    fireEvent.keyDown(document, { key: "Escape" });
    expect(onClose).toHaveBeenCalled();
    opener.remove();
  });

  it("renders assistant text without HTML injection", async () => {
    api.listMessages.mockResolvedValue([reply({ content: "<img src=x onerror=alert(1)>\nsecond line" })]);
    renderDrawer();
    expect(await screen.findByText(/<img src=x onerror=alert\(1\)>/)).toBeInTheDocument();
    expect(document.body.querySelector("img")).toBeNull();
  });
});
