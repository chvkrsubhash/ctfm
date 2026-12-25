"use client";
/**
 * Talks to the API. The access token lives in memory only. When it runs out, one
 * refresh is made with the cookie that scripts cannot read, and the request is repeated.
 */
let token: string | null = null;
let refreshing: Promise<boolean> | null = null;
let onSignedOut: () => void = () => {};

export class ApiError extends Error {
  constructor(message: string, public status: number, public needsCode = false) {
    super(message);
  }
}

export const setToken = (value: string | null) => { token = value; };
export const whenSignedOut = (fn: () => void) => { onSignedOut = fn; };
const hasCookie = () => document.cookie.split("; ").some((c) => c.startsWith("signed_in="));

export function refresh(): Promise<boolean> {
  if (!hasCookie()) return Promise.resolve(false);
  refreshing ??= fetch("/api/v1/auth/refresh", { method: "POST" })
    .then(async (r) => {
      if (r.ok) token = (await r.json()).access_token;
      else if (r.status === 401) token = null;
      else throw new ApiError("The server did not answer. Try again in a moment", r.status);
      return r.ok;
    })
    .finally(() => { refreshing = null; });
  return refreshing;
}

type Options = { method?: string; body?: unknown; form?: FormData };

export async function api<T = void>(path: string, { method, body, form }: Options = {}): Promise<T> {
  const send = () => fetch(`/api/v1${path}`, {
    method: method ?? (body !== undefined || form ? "POST" : "GET"),
    headers: { ...(token && { Authorization: `Bearer ${token}` }), ...(body !== undefined && { "Content-Type": "application/json" }) },
    body: form ?? (body !== undefined ? JSON.stringify(body) : undefined),
  });
  let reply: Response;
  try {
    if (!token && !path.startsWith("/auth/")) await refresh();
    const used = token;
    reply = await send();
    if (reply.status === 401 && used && !path.startsWith("/auth/login")) {
      if ((token && token !== used) || (await refresh())) reply = await send();
      else onSignedOut();
    }
  } catch (e) {
    if (e instanceof ApiError) throw e;
    throw new ApiError("Could not reach the server. Check your connection and try again", 0);
  }
  if (reply.status === 204) return undefined as T;
  const data = await reply.json().catch(() => null);
  if (!reply.ok) {
    const message = typeof data?.detail === "string" ? data.detail : reply.status >= 500
      ? "The server is not answering. It may be starting up, so try again in a minute" : "That did not work. Try again";
    throw new ApiError(message, reply.status, reply.headers.get("X-2FA-Required") === "true");
  }
  return data as T;
}

export const messageOf = (e: unknown) => (e instanceof Error ? e.message : "That did not work. Try again");
