import { render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AuthProvider, useAuth } from "./AuthProvider";
import { getAccessToken, setAccessToken } from "../lib/tokenStore";

function Probe() {
  const { status, user } = useAuth();
  return <div>{status}:{user?.email ?? "-"}</div>;
}

describe("AuthProvider", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("ends anonymous and clears token when refresh fails", async () => {
    setAccessToken("stale");
    vi.stubGlobal("fetch", vi.fn(async () => new Response("{}", { status: 401 })));
    render(<AuthProvider><Probe /></AuthProvider>);
    expect(screen.getByText("loading:-")).toBeInTheDocument();
    await waitFor(() => expect(screen.getByText("anonymous:-")).toBeInTheDocument());
    expect(getAccessToken()).toBeNull();
  });

  it("restores the session via refresh then /me", async () => {
    const user = { id: "1", email: "a@b.co", full_name: "A", created_at: "" };
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) =>
        url === "/api/auth/refresh"
          ? new Response(JSON.stringify({ access_token: "t", token_type: "bearer", user }), { status: 200 })
          : new Response(JSON.stringify(user), { status: 200 }),
      ),
    );
    render(<AuthProvider><Probe /></AuthProvider>);
    await waitFor(() => expect(screen.getByText("authenticated:a@b.co")).toBeInTheDocument());
  });
});
