import type { ApiErrorShape } from "./types";

export class ApiError extends Error {
  code: string;
  details: ApiErrorShape["details"];
  status: number;

  constructor(status: number, shape: ApiErrorShape) {
    super(shape.message);
    this.status = status;
    this.code = shape.code;
    this.details = shape.details;
  }
}

const SAFE_METHODS = new Set(["GET", "HEAD", "OPTIONS"]);

// A 401 from one of these means "wrong credentials" or "no refresh token
// yet" — a normal business-logic error for a page the user isn't
// authenticated on yet, not "your session expired mid-use". Trying the
// silent-refresh-then-redirect dance here just hard-navigates back to the
// very page the user is already on (wiping out the error before it can
// render) instead of ever letting the caller show it.
const AUTH_BOOTSTRAP_PATHS = new Set(["/auth/login", "/auth/refresh"]);

function readCookie(name: string): string | null {
  if (typeof document === "undefined") return null;
  const match = document.cookie.match(new RegExp(`(?:^|; )${name}=([^;]*)`));
  return match ? decodeURIComponent(match[1]) : null;
}

function newRequestId(): string {
  if (typeof crypto !== "undefined" && "randomUUID" in crypto) return crypto.randomUUID();
  return `${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

interface RequestOptions {
  method?: string;
  body?: unknown;
  params?: Record<string, string | number | boolean | undefined>;
}

/**
 * Every browser call to the Django API goes through here: it attaches an
 * X-Request-ID (correlated with backend logs for that same call), attaches
 * the CSRF header for any state-changing request, unwraps the
 * {success, data, error} envelope, and — for an already-authenticated call
 * that comes back 401 — retries once through a silent refresh before giving
 * up and sending the user to /login. AUTH_BOOTSTRAP_PATHS (login, refresh
 * itself) skip that dance entirely: a 401 there is a normal "wrong
 * credentials" business error, not a session that needs refreshing, and
 * should just surface to the caller as an ApiError.
 */
export async function apiFetch<T>(path: string, options: RequestOptions = {}, _retried = false): Promise<T> {
  const method = options.method ?? "GET";
  const query = options.params
    ? "?" +
      new URLSearchParams(
        Object.entries(options.params)
          .filter(([, v]) => v !== undefined && v !== "")
          .map(([k, v]) => [k, String(v)])
      ).toString()
    : "";

  const headers: Record<string, string> = {
    "X-Request-ID": newRequestId(),
  };
  if (options.body !== undefined) headers["Content-Type"] = "application/json";
  if (!SAFE_METHODS.has(method)) {
    const csrfToken = readCookie("csrftoken");
    if (csrfToken) headers["X-CSRFToken"] = csrfToken;
  }

  const response = await fetch(`/api${path}${query}`, {
    method,
    headers,
    credentials: "include",
    body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
  });

  if (response.status === 204) return undefined as T;

  const payload = await response.json();

  if (!payload.success) {
    if (response.status === 401 && !_retried && !AUTH_BOOTSTRAP_PATHS.has(path)) {
      const refreshed = await fetch("/api/auth/refresh", { method: "POST", credentials: "include" });
      if (refreshed.ok) {
        return apiFetch<T>(path, options, true);
      }
      if (typeof window !== "undefined") window.location.href = "/login";
    }
    throw new ApiError(response.status, payload.error);
  }

  return payload.data as T;
}

export const api = {
  get: <T>(path: string, params?: RequestOptions["params"]) => apiFetch<T>(path, { method: "GET", params }),
  post: <T>(path: string, body?: unknown) => apiFetch<T>(path, { method: "POST", body }),
  patch: <T>(path: string, body?: unknown) => apiFetch<T>(path, { method: "PATCH", body }),
  delete: <T>(path: string) => apiFetch<T>(path, { method: "DELETE" }),
};
