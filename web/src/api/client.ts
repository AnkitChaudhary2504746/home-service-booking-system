import { ApiError, toApiError } from "./errors";
import { session } from "./session";

export type Query = Record<string, string | number | boolean | null | undefined>;

export function withQuery(path: string, query: Query = {}): string {
  const params = new URLSearchParams();
  for (const [name, value] of Object.entries(query)) {
    if (value !== undefined && value !== null && value !== "") params.set(name, String(value));
  }
  const text = params.toString();
  return text ? `${path}?${text}` : path;
}

type Options = { body?: unknown; signal?: AbortSignal };

/** Calls our API. `path` starts after /api/v1. */
export async function api<Result>(
  method: "GET" | "POST" | "PUT" | "PATCH" | "DELETE",
  path: string,
  { body, signal }: Options = {},
): Promise<Result> {
  const headers = new Headers();
  const token = path.startsWith("/admin/") ? session.token() : null;
  if (token) headers.set("Authorization", `Bearer ${token}`);
  const isForm = body instanceof URLSearchParams;
  if (body !== undefined && !isForm) headers.set("Content-Type", "application/json");

  let response: Response;
  try {
    response = await fetch(`/api/v1${path}`, {
      method,
      headers,
      signal,
      body: body === undefined ? undefined : isForm ? body : JSON.stringify(body),
    });
  } catch (error) {
    if (signal?.aborted) throw error;
    throw new ApiError(0, "The server cannot be reached. Check that it is running.");
  }

  if (response.status === 204) return undefined as Result;
  const data: unknown = await response.json().catch(() => null);
  if (response.ok) return data as Result;
  // The login has ended: expired, password changed, or the account was deactivated.
  if (response.status === 401 && token) session.end(token);
  throw toApiError(response.status, data);
}

/** Ends the login on the server, and in this browser even if the server does not answer. */
export async function logOut(): Promise<void> {
  try {
    await api<void>("POST", "/admin/me/logout", { signal: AbortSignal.timeout(5000) });
  } catch {
    // The token ends by itself after a few hours.
  }
  session.forget();
}
