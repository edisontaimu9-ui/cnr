import { lasting } from "./store";

const SESSION = "chakudya:session";
const TIMEOUT = 20_000;

export interface Session { token: string; email: string; expiresAt: number }

export class ApiError extends Error {
  constructor(message: string, readonly status = 0) { super(message); }
}

let base: Promise<string> | null = null;

/** The API's address. Caddy answers /config.json, so one build works on every server. */
export function apiBase(): Promise<string> {
  base ??= fetch("/config.json")
    .then((r) => r.json())
    .then((c: { api: string }) => c.api.replace(/\/+$/, ""))
    .catch(() => { base = null; throw new ApiError("Couldn't load this page's settings. Reload to try again."); });
  return base;
}

export async function call<T>(method: string, path: string, options: { body?: unknown; token?: string; accept?: number } = {}): Promise<T> {
  const address = await apiBase();
  const headers: Record<string, string> = {};
  if (options.token) headers.Authorization = `Bearer ${options.token}`;
  if (options.body !== undefined) headers["Content-Type"] = "application/json";
  let reply: Response;
  try {
    reply = await fetch(address + path, {
      method, headers, signal: AbortSignal.timeout(TIMEOUT),
      body: options.body === undefined ? undefined : JSON.stringify(options.body),
    });
  } catch {
    throw new ApiError("Couldn't reach Chakudya. Check your connection and try again.");
  }
  const body = await reply.json().catch(() => null);
  if (!reply.ok && !(body && reply.status === options.accept)) {
    throw new ApiError(typeof body?.message === "string" ? body.message : `Something went wrong (${reply.status}). Try again.`, reply.status);
  }
  return body as T;
}

// ── who is signed in ────────────────────────────────────────

export function session(): Session | null {
  try {
    const found = JSON.parse(lasting.get(SESSION) ?? "null") as Session | null;
    return found?.token && found.expiresAt > Date.now() ? found : null;
  } catch { return null; }
}

export interface SignedIn { token: string; expires_in: number; user: { email: string } }

export function remember(reply: SignedIn): Session {
  const made = { token: reply.token, email: reply.user.email, expiresAt: Date.now() + reply.expires_in * 1000 };
  lasting.set(SESSION, JSON.stringify(made));
  return made;
}

export function forget(): void { lasting.set(SESSION, null); }
