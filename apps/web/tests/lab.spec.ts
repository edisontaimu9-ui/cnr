import { expect, test, type Page } from "@playwright/test";

type Answer = { status?: number; body?: unknown };
interface Asked { method: string; path: string; query: URLSearchParams; body: string | null; login: string | undefined }

const at = "2027-01-01T08:00:00Z";
const ALL = ["read:catalog", "read:models", "read:datasets", "read:dataset_rows", "write:datasets", "read:notes", "write:notes", "read:audit", "manage:keys"];
const SET = { id: 3, name: "Clinic <b>visits</b>", description: "", sensitivity: "restricted", created_by: "Grace", created_at: at, version_count: 1 };
const VERSION = { id: 9, version: 1, row_count: 40, column_count: 2, sha256: "abcdef0123456789", file_format: "csv", deidentified: true, approval_ref: "Made up", created_by: "Grace", created_at: at,
  schema_info: { columns: [{ name: "age", kind: "numeric", missing_pct: 0, unique: 40, min: 20, max: 59, mean: 39.5 }] }, report_json: { dropped: [{ column: "phone" }], warnings: ["Small groups"], k_anonymity: { k_min: null } } };
const NOTE = { id: 5, subject_type: "dataset", subject_id: "3", kind: "warning", title: "Ages look rounded", body: "Line one\nLine two", tags: ["data quality"], pinned: false, created_by: "Grace", created_at: at, updated_at: at, archived_at: null, edits: 0 };
const KEY = { id: 1, name: "Old phone", role: "viewer", prefix: "ab12", created_by: "Ed", created_at: at, last_used_at: null, revoked_at: null };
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
async function open(page: Page, hash = "", more: Record<string, Answer> = {}, signedIn = true): Promise<Asked[]> {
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

test("a key signs in, for this tab only", async ({ page }) => {
  const asked = await open(page, "", {}, false);
  expect(asked).toEqual([]);
  await page.getByLabel("Access key").fill(" made-up-key ");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByText("Estimates only, made up.")).toBeVisible();
  expect(asked[0]?.login).toBe("Bearer made-up-key");
  expect(await page.evaluate(() => JSON.stringify(localStorage))).not.toContain("made-up-key");
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByText("Signed out.")).toBeVisible();
  expect(await page.evaluate(() => sessionStorage.length)).toBe(0);
});

test("a wrong key is refused and not kept", async ({ page }) => {
  await open(page, "", { "GET /v1/me": { status: 401, body: { detail: "Missing or invalid API key." } } }, false);
  await page.getByLabel("Access key").fill("wrong");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByText("That key was not accepted.")).toBeVisible();
  expect(await page.evaluate(() => sessionStorage.length)).toBe(0);
});

test("a viewer sees only what the role allows", async ({ page }) => {
  await open(page, "#access", { "GET /v1/me": { body: { name: "V", role: "viewer", permissions: ["read:catalog", "read:datasets"] } } });
  await expect(page.getByRole("heading", { name: "Overview" })).toBeVisible();
  await expect(page.getByRole("navigation", { name: "Laboratory pages" }).getByRole("link")).toHaveText(["Overview", "Models", "Datasets"]);
  await page.getByRole("link", { name: "Datasets", exact: true }).click();
  await expect(page.getByRole("link", { name: "Clinic <b>visits</b>" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Create dataset" })).toHaveCount(0);
});

test("a dataset shows what was changed in it, and its rows only when asked", async ({ page }) => {
  const asked = await open(page, "#datasets/3", { "GET /v1/datasets/3/versions/1/preview": { body: { columns: ["age"], rows: [[41], [null]] } } });
  await expect(page.getByText("Dropped: phone")).toBeVisible();
  await expect(page.getByText("Ages look rounded")).toBeVisible();
  expect(asked.some((a) => a.path.endsWith("/preview"))).toBe(false); // each look is written in the audit log
  await page.getByRole("button", { name: "See 20 rows" }).click();
  await expect(page.getByRole("rowheader", { name: "41" })).toBeVisible();
});

test("a new version: a flagged column is dropped, or kept only with a reason", async ({ page }) => {
  const column = { kind: "numeric", category: "none", reason: null, suggested: "keep", can_keep: true, profile: { missing_pct: 0 } };
  const asked = await open(page, "#datasets/3", {
    "POST /v1/datasets/inspect": { body: { rows: 40, warnings: [], pseudonymisation_available: true, date_assumptions: {}, columns: [
      { ...column, name: "age" }, { ...column, name: "village", kind: "categorical", category: "direct_identifier", reason: "A place.", suggested: "drop", profile: { hidden: true } },
      { ...column, name: "phone", category: "value_pii", suggested: "drop", can_keep: false, profile: { hidden: true } }] } },
    "POST /v1/datasets/3/versions": { status: 422, body: { detail: [{ loc: ["body", "approval_ref"], msg: "too short" }] } } });
  await page.getByLabel("File").setInputFiles({ name: "a.csv", mimeType: "text/csv", buffer: Buffer.from("age\n1") });
  await page.getByRole("button", { name: "Look at the file" }).click();
  await expect(page.getByLabel("What to do with phone").locator("option")).toHaveText(["Drop", "Replace with a code"]);
  await page.getByLabel("What to do with village").selectOption("keep");
  await page.getByLabel("Why village must be kept").fill("Needed for the map");
  await page.getByLabel("Approval reference").fill("Made up");
  await page.getByRole("button", { name: "Create version" }).click();
  await expect(page.getByText("approval_ref: too short")).toBeVisible();
  const sent = asked.find((a) => a.method === "POST" && a.path === "/v1/datasets/3/versions")?.body ?? "";
  expect(sent).toContain('{"name":"village","action":"keep","override_reason":"Needed for the map"}');
  expect(sent).toContain('{"name":"phone","action":"drop","override_reason":null}');
});

test("notes: write one, search, and archive", async ({ page }) => {
  const asked = await open(page, "#notes", { "POST /v1/notes": { status: 201, body: NOTE }, "DELETE /v1/notes/5": { status: 204 } });
  await page.getByRole("button", { name: "New note" }).click();
  await page.getByLabel("Title").fill("Use 2025 cut-offs");
  await page.getByLabel("What should the lab remember?").fill("Agreed today.");
  await page.getByLabel("Tags, separated by commas").fill("muac, , cut-offs");
  await page.getByRole("button", { name: "Save note" }).click();
  await expect(page.getByRole("button", { name: "New note" })).toBeVisible();
  expect(JSON.parse(asked.find((a) => a.method === "POST")?.body ?? "{}")).toEqual({ kind: "note", title: "Use 2025 cut-offs", body: "Agreed today.", pinned: false, tags: ["muac", "cut-offs"], subject_type: "general" });
  await page.getByRole("searchbox", { name: "Search" }).fill("rounded");
  await page.getByRole("button", { name: "Search" }).click();
  await expect.poll(() => asked.some((a) => a.query.get("q") === "rounded")).toBe(true);
  await page.getByRole("button", { name: "Archive Ages look rounded" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Archive" }).click();
  await expect.poll(() => asked.some((a) => a.method === "DELETE")).toBe(true);
});

test("access: a new key is shown once, and another is revoked", async ({ page }) => {
  const asked = await open(page, "#access", { "POST /v1/admin/keys": { status: 201, body: { ...KEY, key: "cnrml_made_up" } }, "DELETE /v1/admin/keys/1": { status: 204 } });
  await page.getByLabel("Name").fill("Grace");
  await page.getByLabel("Role").selectOption("clinical_reviewer");
  await page.getByRole("button", { name: "Create key" }).click();
  await expect(page.getByText("cnrml_made_up")).toBeVisible();
  expect(JSON.parse(asked.find((a) => a.method === "POST")?.body ?? "{}")).toEqual({ name: "Grace", role: "clinical_reviewer" });
  await page.getByRole("button", { name: "I've saved it" }).click();
  await expect(page.getByText("cnrml_made_up")).toHaveCount(0);
  await page.getByRole("button", { name: "Revoke Old phone" }).click();
  await page.getByRole("button", { name: "Revoke key" }).click();
  await expect(page.getByText('"Old phone" is revoked.')).toBeVisible();
});

for (const name of ["overview", "models", "datasets", "datasets/3", "notes", "audit", "access"]) {
  test(`${name} fits the screen`, async ({ page }) => {
    await open(page, `#${name}`);
    await expect(page.getByRole("button", { name: "Refresh" })).toBeEnabled();
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
  });
}
