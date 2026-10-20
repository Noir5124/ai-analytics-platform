import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, apiFetch, onSessionExpired, refreshAccessToken } from "./api";
import { getAccessToken, setAccessToken } from "./tokenStore";

type Handler = (url: string, init: RequestInit) => Response | Promise<Response>;

function json(status: number, body: unknown): Response {
  return new Response(body === null ? null : JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function mockFetch(handler: Handler) {
  const fn = vi.fn((url: RequestInfo | URL, init?: RequestInit) =>
    Promise.resolve(handler(String(url), init ?? {})),
  );
  vi.stubGlobal("fetch", fn);
  return fn;
}

const authHeader = (init: RequestInit) =>
  new Headers(init.headers).get("Authorization");

describe("api client", () => {
  beforeEach(() => setAccessToken(null));
  afterEach(() => vi.unstubAllGlobals());

  it("refresh is single-flight", async () => {
    let refreshCalls = 0;
    mockFetch(async (url, init) => {
      if (url === "/api/auth/refresh") {
        refreshCalls += 1;
        await new Promise((r) => setTimeout(r, 10));
        return json(200, { access_token: "new", token_type: "bearer", user: {} });
      }
      return authHeader(init) === "Bearer new"
        ? json(200, { ok: url })
        : json(401, { code: "unauthorized", message: "no", details: null });
    });
    setAccessToken("old");

    const [a, b] = await Promise.all([
      apiFetch<{ ok: string }>("/api/datasets"),
      apiFetch<{ ok: string }>("/api/runs"),
    ]);

    expect(refreshCalls).toBe(1);
    expect(a.ok).toBe("/api/datasets");
    expect(b.ok).toBe("/api/runs");
    expect(getAccessToken()).toBe("new");
  });

  it("failed refresh clears the token and the original call rejects", async () => {
    mockFetch((url) =>
      url === "/api/auth/refresh"
        ? json(401, { code: "invalid_token", message: "x", details: null })
        : json(401, { code: "unauthorized", message: "no", details: null }),
    );
    setAccessToken("old");

    await expect(apiFetch("/api/datasets")).rejects.toMatchObject({ status: 401 });
    expect(getAccessToken()).toBeNull();
  });

  it("refresh can be retried after a completed attempt", async () => {
    let calls = 0;
    mockFetch(() => {
      calls += 1;
      return json(401, { code: "x", message: "x", details: null });
    });
    expect(await refreshAccessToken()).toBe(false);
    expect(await refreshAccessToken()).toBe(false);
    expect(calls).toBe(2);
  });

  it("throws ApiError with server code", async () => {
    mockFetch(() =>
      json(409, { code: "email_taken", message: "Email taken", details: { f: 1 } }),
    );
    const err = (await apiFetch("/api/x").catch((e) => e)) as ApiError;
    expect(err).toBeInstanceOf(ApiError);
    expect(err.code).toBe("email_taken");
    expect(err.status).toBe(409);
    expect(err.details).toEqual({ f: 1 });
  });

  it("does not refresh on auth endpoints", async () => {
    const fn = mockFetch(() =>
      json(401, { code: "invalid_credentials", message: "bad", details: null }),
    );
    await expect(
      apiFetch("/api/auth/login", { method: "POST", body: "{}" }),
    ).rejects.toMatchObject({ code: "invalid_credentials", status: 401 });
    expect(fn).toHaveBeenCalledTimes(1);
  });

  it("returns undefined for 204 and sends credentials + bearer", async () => {
    const fn = mockFetch(() => new Response(null, { status: 204 }));
    setAccessToken("tok");
    expect(await apiFetch("/api/auth/logout", { method: "POST" })).toBeUndefined();
    const init = fn.mock.calls[0][1] as RequestInit;
    expect(init.credentials).toBe("include");
    expect(authHeader(init)).toBe("Bearer tok");
  });
  it("notifies subscribers when a refresh triggered by apiFetch fails", async () => {
    mockFetch(() => json(401, { code: "unauthorized", message: "no" }));
    const cb = vi.fn();
    const unsubscribe = onSessionExpired(cb);
    await expect(apiFetch("/api/datasets")).rejects.toBeInstanceOf(ApiError);
    expect(cb).toHaveBeenCalledTimes(1);
    unsubscribe();
    await expect(apiFetch("/api/datasets")).rejects.toBeInstanceOf(ApiError);
    expect(cb).toHaveBeenCalledTimes(1);
  });
});
