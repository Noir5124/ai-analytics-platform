import { getAccessToken, setAccessToken } from "./tokenStore";

export class ApiError extends Error {
  code: string;
  status: number;
  details: unknown;

  constructor(status: number, code: string, message: string, details: unknown = null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

const expiredListeners = new Set<() => void>();

/** Subscribe to mid-session expiry (a refresh triggered by apiFetch failed). Returns an unsubscribe fn. */
export function onSessionExpired(cb: () => void): () => void {
  expiredListeners.add(cb);
  return () => {
    expiredListeners.delete(cb);
  };
}

/** Notify subscribers that the session is gone (used by non-fetch transports such as XHR uploads). */
export function notifySessionExpired(): void {
  expiredListeners.forEach((cb) => cb());
}

const REFRESH_PATH = "/api/auth/refresh";
let refreshInFlight: Promise<boolean> | null = null;

/** Single-flight: concurrent callers share one in-flight refresh request. */
export function refreshAccessToken(): Promise<boolean> {
  if (!refreshInFlight) {
    refreshInFlight = doRefresh().finally(() => {
      refreshInFlight = null;
    });
  }
  return refreshInFlight;
}

async function doRefresh(): Promise<boolean> {
  try {
    const res = await fetch(REFRESH_PATH, { method: "POST", credentials: "include" });
    if (!res.ok) {
      setAccessToken(null);
      return false;
    }
    const body = (await res.json()) as { access_token?: string };
    if (!body.access_token) {
      setAccessToken(null);
      return false;
    }
    setAccessToken(body.access_token);
    return true;
  } catch {
    setAccessToken(null);
    return false;
  }
}

function send(path: string, init: RequestInit): Promise<Response> {
  const headers = new Headers(init.headers);
  const token = getAccessToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (typeof init.body === "string" && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  return fetch(path, { ...init, headers, credentials: "include" });
}

async function toApiError(res: Response): Promise<ApiError> {
  let body: { code?: string; message?: string; details?: unknown } = {};
  try {
    body = await res.json();
  } catch {
    // non-JSON error body
  }
  return new ApiError(
    res.status,
    body.code ?? "unknown_error",
    body.message ?? res.statusText ?? "Request failed",
    body.details ?? null,
  );
}

export async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  let res = await send(path, init);
  if (res.status === 401 && !path.startsWith("/api/auth/")) {
    if (await refreshAccessToken()) {
      res = await send(path, init);
    } else {
      notifySessionExpired();
    }
  }
  if (!res.ok) throw await toApiError(res);
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}
