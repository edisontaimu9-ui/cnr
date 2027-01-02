import { lasting } from "./store";

const SESSION = "chakudya:session";
const TIMEOUT = 20_000;

export interface Session { token: string; email: string; expiresAt: number }

export class ApiError extends Error {
  /** `detail` is what else the API said, such as a list of what is wrong in a file. */
  constructor(message: string, readonly status = 0, readonly detail: unknown = null) { super(message); }
}

interface Server { api: string; contact?: string; support?: string }
let server: Promise<Server> | null = null;

/** What differs between servers. Caddy answers /config.json, so one build works on all of them. */
export function serverSettings(): Promise<Server> {
  server ??= fetch("/config.json").then((r) => r.json() as Promise<Server>)
    .catch(() => { server = null; throw new ApiError("Couldn't load this page's settings. Reload to try again."); });
  return server;
}
export const apiBase = async () => (await serverSettings()).api.replace(/\/+$/, "");

interface Said { message?: unknown; issue?: { diagnostics?: unknown }[]; detail?: unknown }

/** Why the API refused, in its words. /fhir and the ML laboratory each answer in their own shape. */
function reason(body: Said | null, status: number): ApiError {
  let says = body?.message ?? body?.issue?.[0]?.diagnostics ?? body?.detail;
  let detail: unknown = null;
  if (Array.isArray(says)) says = says.map((e: { loc?: unknown[]; msg?: string }) => `${(e.loc ?? []).slice(1).join(" ") || "input"}: ${e.msg ?? "invalid"}`).join("; ");
  else if (says && typeof says === "object") { detail = says; says = (says as Said).message; }
  return new ApiError(typeof says === "string" ? says : `Something went wrong (${status}). Try again.`, status, detail);
}

interface Options { body?: unknown; token?: string; accept?: number; at?: string; wait?: number }

async function send(method: string, path: string, options: Options): Promise<Response> {
  const address = options.at ?? await apiBase();
  const headers: Record<string, string> = {};
  if (options.token) headers.Authorization = `Bearer ${options.token}`;
  const form = options.body instanceof FormData;
  if (options.body !== undefined && !form) headers["Content-Type"] = "application/json"; // the browser names a form's own type
  try {
    return await fetch(address + path, {
      method, headers, signal: AbortSignal.timeout(options.wait ?? TIMEOUT),
      body: options.body === undefined ? undefined : form ? (options.body as FormData) : JSON.stringify(options.body),
    });
  } catch {
    throw new ApiError("Couldn't reach Chakudya. Check your connection and try again.");
  }
}

/** For answers that are a file to keep. */
export async function file(method: string, path: string, options: Options = {}): Promise<Blob> {
  const reply = await send(method, path, { wait: 120_000, ...options });
  if (!reply.ok) throw reason(await reply.json().catch(() => null), reply.status);
  return reply.blob();
}

/** `at` is the address of another API, such as the ML laboratory's. `wait` is for answers that take long. */
export async function call<T>(method: string, path: string, options: Options = {}): Promise<T> {
  const reply = await send(method, path, options);
  const body = await reply.json().catch(() => null);
  if (!reply.ok && !(body && reply.status === options.accept)) throw reason(body, reply.status);
  return body as T;
}

/** Sends a form with a file. Unlike call(), it can say how much has gone, 0 to 1, and may take long. */
export async function upload<T>(path: string, form: FormData, token: string, onSent: (share: number) => void, at?: string): Promise<T> {
  const address = at ?? await apiBase();
  return new Promise((resolve, reject) => {
    const request = new XMLHttpRequest();
    request.open("POST", address + path);
    request.setRequestHeader("Authorization", `Bearer ${token}`);
    request.upload.onprogress = (e) => { if (e.lengthComputable) onSent(e.loaded / e.total); };
    request.onerror = () => reject(new ApiError("The upload stopped. Check your connection and try again."));
    request.onload = () => {
      let body: Said | null = null;
      try { body = JSON.parse(request.responseText); } catch { /* not JSON */ }
      if (request.status < 300 && body) resolve(body as T);
      else reject(reason(body, request.status));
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
