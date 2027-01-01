import type { Page } from "@playwright/test";

export type Answer = { status?: number; body?: unknown };
export interface Asked { method: string; path: string; query: URLSearchParams; body: string | null; login: string | undefined }

const at = "2027-01-01T08:00:00Z";
export const ALL = ["read:catalog", "read:models", "read:datasets", "read:dataset_rows", "write:datasets", "read:notes", "write:notes", "read:audit", "manage:keys", "read:experiments", "write:experiments", "write:models", "predict:models", "read:explorations", "write:explorations", "read:hotspots", "write:hotspots", "deploy:models", "read:nlp", "run:nlp", "approve:models", "approve:corpora", "use:llm", "read:llm", "summarise:llm", "review:llm", "write:llm_gold", "rate:llm", "export:llm_train", "read:integration", "manage:sync"];
const SET = { id: 3, name: "Clinic <b>visits</b>", description: "", sensitivity: "restricted", created_by: "Grace", created_at: at, version_count: 1 };
const VERSION = { id: 9, version: 1, row_count: 40, column_count: 2, sha256: "abcdef0123456789", file_format: "csv", deidentified: true, approval_ref: "Made up", created_by: "Grace", created_at: at,
  schema_info: { columns: [{ name: "age", kind: "numeric", missing_pct: 0, unique: 40, min: 20, max: 59, mean: 39.5 }] }, report_json: { dropped: [{ column: "phone" }], warnings: ["Small groups"], k_anonymity: { k_min: null } } };
export const NOTE = { id: 5, subject_type: "dataset", subject_id: "3", kind: "warning", title: "Ages look rounded", body: "Line one\nLine two", tags: ["data quality"], pinned: false, created_by: "Grace", created_at: at, updated_at: at, archived_at: null, edits: 0 };
export const KEY = { id: 1, name: "Old phone", role: "viewer", prefix: "ab12", created_by: "Ed", created_at: at, last_used_at: null, revoked_at: null };
const counts = { model_definitions: 19, datasets: 1, dataset_versions: 1, experiments: 0, explorations: 0, hotspot_analyses: 0, model_versions: 0, deployed_models: 0 };
const BASE: Record<string, Answer> = {
  "GET /v1/me": { body: { name: "Ed", role: "admin", permissions: ALL } },
  "GET /v1/overview": { body: { service: { version: "1", environment: "test" }, safety_notice: "Estimates only, made up.", counts } },
  "GET /v1/catalog": { body: [{ slug: "h", name: "Hypertension risk", task_type: "classification", description: "Made up.", status: "in_development" }] },
  "GET /v1/models/versions": { body: [{ model_slug: "h", version: 2, status: "deployed" }] },
  "GET /v1/datasets": { body: [SET] }, "GET /v1/datasets/3": { body: { ...SET, versions: [VERSION] } },
  "GET /v1/notes": { body: [NOTE] }, "GET /v1/admin/keys": { body: [KEY] },
  "GET /v1/audit": { body: [{ id: 1, ts: at, actor_name: null, role: null, action: "auth.denied", resource_type: null, resource_id: null }] },
};

/** A made-up laboratory. Opened as somebody who has signed in, unless told otherwise. */
export async function open(page: Page, hash = "", more: Record<string, Answer> = {}, signedIn = true): Promise<Asked[]> {
  const asked: Asked[] = [];
  await page.route("**/config.json", (r) => r.fulfill({ json: { api: "http://api.test" } }));
  await page.route("**/lab/api/**", (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const path = url.pathname.replace("/lab/api", "");
    asked.push({ method: request.method(), path, query: url.searchParams, body: request.postData(), login: request.headers().authorization });
    const answer = { ...BASE, ...more }[`${request.method()} ${path}`] ?? { status: 404, body: { detail: "Not in this test" } };
    return answer.status === 204 ? route.fulfill({ status: 204 }) : route.fulfill({ status: answer.status ?? 200, json: answer.body });
  });
  if (signedIn) await page.addInitScript(() => sessionStorage.setItem("chakudya:lab", "made-up-key"));
  await page.goto(`/lab/${hash}`);
  return asked;
}
