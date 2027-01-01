import { useCallback, useEffect, useRef, useState } from "preact/hooks";
import { ApiError } from "../lib/api";

const EVERY = 60_000;

/** Calls the API as the admin. A 401 sends the person back to sign in. */
export type Ask = <T>(method: string, path: string, options?: { body?: unknown; accept?: number }) => Promise<T>;

export interface Loaded<T> { data: T | null; problem: string; at: Date | null; busy: boolean; reload: () => Promise<void> }

export const problemOf = (error: unknown) => (error instanceof ApiError ? error.message : "Something went wrong. Try again.");

/** Loads now and every minute while the page is being looked at. Old figures stay if one load fails. */
export function useLoaded<T>(load: () => Promise<T>): Loaded<T> {
  const [data, setData] = useState<T | null>(null);
  const [problem, setProblem] = useState("");
  const [at, setAt] = useState<Date | null>(null);
  const [busy, setBusy] = useState(true);
  const work = useRef(load);
  work.current = load;
  const reload = useCallback(async () => {
    setBusy(true);
    try {
      setData(await work.current());
      setAt(new Date());
      setProblem("");
    } catch (error) { setProblem(problemOf(error)); }
    setBusy(false);
  }, []);
  useEffect(() => {
    void reload();
    const timer = setInterval(() => { if (!document.hidden) void reload(); }, EVERY);
    return () => clearInterval(timer);
  }, [reload]);
  return { data, problem, at, busy, reload };
}

// ── what /admin/overview says ───────────────────────────────

export interface KeyUsage { id: number; label: string; role: string; owner_email: string | null; last_used_at: string | null; today: number; last_7_days: number; daily: number[] }
export interface Overview {
  registry: { label: string; table: string; count: number | null }[];
  packaged_review: Record<"pending" | "approved" | "rejected", number | null>;
  rag_ingest_jobs: Record<"queued" | "processing" | "done" | "failed", number | null>;
  api_keys: { total: number | null; active: number; by_role: Record<string, number>; usage_today: number; usage_last_7_days: number; usage_daily: { day: string; count: number }[]; top: KeyUsage[] };
}
export const overviewOf = (ask: Ask) => ask<{ data: Overview }>("GET", "/admin/overview").then((r) => r.data);
