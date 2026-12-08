// HTTP calls to the FastAPI server (app/server). Same origin: in dev mode Vite forwards
// /api to :8000, in production the server serves the client itself.
import type { Issue } from "./types";

/** A failed call. `issues` is set for 422 (invalid season or request, `ErrorOut`). */
export class ApiError extends Error {
  readonly status: number;
  readonly issues: Issue[];

  constructor(status: number, message: string, issues: Issue[] = []) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.issues = issues;
  }
}

async function call<T>(path: string, init: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(path, init);
  } catch {
    throw new ApiError(0, "network");
  }
  if (res.ok) return (await res.json()) as T;
  let body: unknown;
  try {
    body = await res.json();
  } catch {
    body = undefined;
  }
  const issues = issuesOf(body);
  throw new ApiError(res.status, issues[0]?.message ?? res.statusText, issues);
}

/** The issue list of an error body (`{issues: [...]}`), [] for anything else. */
export function issuesOf(body: unknown): Issue[] {
  if (typeof body !== "object" || body === null || !("issues" in body)) return [];
  const list = (body as { issues: unknown }).issues;
  return Array.isArray(list) ? (list as Issue[]) : [];
}

export function apiGet<T>(path: string, signal?: AbortSignal): Promise<T> {
  return call<T>(path, signal ? { signal } : {});
}

export function apiPost<T>(path: string, body: unknown, signal?: AbortSignal): Promise<T> {
  const init: RequestInit = {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  };
  if (signal) init.signal = signal;
  return call<T>(path, init);
}
