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
  const says = body?.message ?? body?.issue?.[0]?.diagnostics; // /fhir answers in its own shape
  if (!reply.ok && !(body && reply.status === options.accept)) {
    throw new ApiError(typeof says === "string" ? says : `Something went wrong (${reply.status}). Try again.`, reply.status);
  }
  return body as T;
}

/** Sends a form with a file. Unlike call(), it can say how much has gone, 0 to 1, and may take long. */
export async function upload<T>(path: string, form: FormData, token: string, onSent: (share: number) => void): Promise<T> {
  const address = await apiBase();
  return new Promise((resolve, reject) => {
    const request = new XMLHttpRequest();
    request.open("POST", address + path);
    request.setRequestHeader("Authorization", `Bearer ${token}`);
    request.upload.onprogress = (e) => { if (e.lengthComputable) onSent(e.loaded / e.total); };
    request.onerror = () => reject(new ApiError("The upload stopped. Check your connection and try again."));
    request.onload = () => {
      let body: { message?: string } | null = null;
      try { body = JSON.parse(request.responseText); } catch { /* not JSON */ }
      if (request.status < 300 && body) resolve(body as T);
      else reject(new ApiError(body?.message ?? `Something went wrong (${request.status}). Try again.`, request.status));
    };
    request.send(form);
  });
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
