import { expect, test, type Page } from "@playwright/test";
import { api, signedIn, type Answer } from "./api";

const days = ["2026-12-26", "2026-12-27", "2026-12-28", "2026-12-29", "2026-12-30", "2026-12-31", "2027-01-01"];
const daily = [0, 3, 1, 0, 2, 9, 4];
const KEYS = [
  { id: 1, label: "Clinic <b>app</b>", role: "consumer", key_prefix: "cnr_ab12", owner_email: "dev@example.org", last_used_at: new Date().toISOString(), revoked_at: null },
  { id: 2, label: "Old reviewer", role: "reviewer", key_prefix: null, owner_email: null, last_used_at: null, revoked_at: "2026-12-01T00:00:00Z" }];
const OVERVIEW = {
  registry: [{ label: "Foods", table: "foods", count: 1316 }, { label: "Renal foods", table: "renal_foods", count: null }],
  packaged_review: { pending: 2, approved: 14, rejected: 1 }, rag_ingest_jobs: { queued: 0, processing: 0, done: 5, failed: 0 },
  api_keys: { total: 2, active: 1, by_role: { consumer: 1 }, usage_today: 4, usage_last_7_days: 19, usage_daily: days.map((day, i) => ({ day, count: daily[i] })), top: [{ ...KEYS[0], today: 4, last_7_days: 19, daily }] } };
const FOOD = { id: 7, product_name: "Made-up crackers", brand: "Brand", barcode: "123", source: "ocr_ai", submitted_at: "2026-12-30T00:00:00Z", serving_size: null, ingredients_text: "Flour, salt", energy_kcal: 100, protein_g: 10, carbs_g: 60, fat_g: 20, iron_mg: 0 };
const HEALTH = { status: "healthy", services: { database: { status: "ok" }, groq: { status: "not_configured" } } };

const admin = (is: boolean | null): Answer => ({ body: { user: { email: "me@example.org", admin: is } } });
const BASE: Record<string, Answer | (() => Answer)> = { "GET /auth/user": admin(true), "GET /admin/overview": { body: { data: OVERVIEW } }, "GET /health": { body: HEALTH }, "GET /admin/keys": { body: { data: KEYS } }, "POST /auth/logout": { body: {} } };

async function open(page: Page, hash = "", more: typeof BASE = {}) {
  await signedIn(page);
  const asked = await api(page, { ...BASE, ...more });
  await page.goto(`/admin/${hash}`);
  return asked;
}

test("nothing is asked for before signing in", async ({ page }) => {
  const asked = await api(page, BASE);
  await page.goto("/admin/");
  await expect(page.getByLabel("Email")).toBeVisible();
  await expect(page.getByRole("button", { name: "Create account" })).toHaveCount(0);
  expect(asked.map((a) => a.path)).toEqual(["/auth/providers"]);
});

test("somebody who is not an admin is told so", async ({ page }) => {
  const asked = await open(page, "", { "GET /auth/user": admin(null) });
  await expect(page.getByText("me@example.org is not an approved admin.")).toBeVisible();
  expect(asked.some((a) => a.path.startsWith("/admin"))).toBe(false);
});

test("an admin who signed in long ago signs in again", async ({ page }) => {
  await open(page, "", { "GET /auth/user": admin(false) });
  await expect(page.getByText("Admin sign-in lasts 12 hours.")).toBeVisible();
  await expect(page.getByLabel("Email")).toBeVisible();
});

test("the overview shows what needs attention", async ({ page }) => {
  await open(page);
  await expect(page.getByRole("link", { name: "2 Foods to review" })).toBeVisible();
  await expect(page.getByText("Everything needed is working")).toBeVisible();
  await expect(page.getByText("1,316 in all")).toBeVisible();
  await page.getByRole("link", { name: "2 Foods to review" }).click();
  await expect(page.getByRole("heading", { name: "Food review" })).toBeVisible();
});

test("a degraded service is shown, not treated as a failed page", async ({ page }) => {
  await open(page, "", { "GET /health": { status: 503, body: { status: "degraded", services: { valkey: { status: "error", detail: "No answer" } } } } });
  await expect(page.getByText("Something needed is not working")).toBeVisible();
  await expect(page.getByText("No answer")).toBeVisible();
});

test("keys: usage, filter, and revoking asks first", async ({ page }) => {
  const asked = await open(page, "#keys", { "DELETE /admin/keys/1": { body: {} } });
  await expect(page.getByRole("heading", { name: "Clinic <b>app</b>" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Old reviewer" })).toHaveCount(0);
  await page.getByRole("button", { name: "Revoked", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Old reviewer" })).toBeVisible();
  await page.getByRole("button", { name: "Active", exact: true }).click();
  await page.getByRole("button", { name: /^Revoke Clinic/ }).click();
  await expect(page.getByText("It was used in the last 24 hours.")).toBeVisible();
  expect(asked.some((a) => a.method === "DELETE")).toBe(false);
  await page.getByRole("button", { name: "Revoke key" }).click();
  await expect(page.getByText("is revoked.")).toBeVisible();
});

test("a reviewer key is made at once, an admin key only after a warning", async ({ page }) => {
  const asked = await open(page, "#keys", { "POST /admin/keys": { body: { key: "cnr_made_up" } } });
  await page.getByLabel("Name").fill("Grace");
  await page.getByRole("button", { name: "Create key" }).click();
  await expect(page.getByText("cnr_made_up")).toBeVisible();
  await page.getByRole("button", { name: "I've saved it" }).click();
  await page.getByLabel("Name").fill("Root");
  await page.getByLabel("What it may do").selectOption("admin");
  await page.getByRole("button", { name: "Create key" }).click();
  await page.getByRole("button", { name: "Cancel" }).click();
  await page.getByRole("button", { name: "Create key" }).click();
  await page.getByRole("button", { name: "Create admin key" }).click();
  await expect(page.getByText("cnr_made_up")).toBeVisible();
  expect(asked.filter((a) => a.method === "POST").map((a) => a.body)).toEqual([{ label: "Grace", role: "reviewer" }, { label: "Root", role: "admin" }]);
});

test("foods: a doubtful label is flagged, and approving asks first", async ({ page }) => {
  const asked = await open(page, "#review", { "GET /packaged/pending": { body: { data: [FOOD] } }, "POST /packaged/7/approve": { body: {} } });
  await expect(page.getByText("it says 100 kcal, but its protein, carbohydrate and fat add up to about 460 kcal")).toBeVisible();
  await expect(page.getByText("0 mg")).toBeVisible(); // a zero is a value
  await page.getByRole("button", { name: "Approve Made-up crackers" }).click();
  await page.getByRole("button", { name: "Approve", exact: true }).click();
  await expect(page.getByText('"Made-up crackers" is approved.')).toBeVisible();
  await expect(page.getByText("Nothing is waiting for review.")).toBeVisible();
  expect(asked.some((a) => a.path === "/packaged/7/approve")).toBe(true);
});

test("foods: rejecting needs a reason", async ({ page }) => {
  const asked = await open(page, "#review", { "GET /packaged/pending": { body: { data: [FOOD] } }, "POST /packaged/7/reject": { body: {} } });
  await page.getByRole("button", { name: "Reject Made-up crackers" }).click();
  await page.getByRole("button", { name: "Reject", exact: true }).click();
  expect(asked.some((a) => a.method === "POST")).toBe(false);
  await page.getByLabel(/^Why/).fill("Blurred label");
  await page.getByRole("button", { name: "Reject", exact: true }).click();
  await expect(page.getByText("is rejected.")).toBeVisible();
  expect(asked.find((a) => a.method === "POST")?.body).toEqual({ reason: "Blurred label" });
});

test("old figures stay when a refresh fails", async ({ page }) => {
  let down = false;
  await open(page, "", { "GET /admin/overview": () => (down ? { status: 502, body: { message: "The database could not be read" } } : { body: { data: OVERVIEW } }) });
  await expect(page.getByText("1,316 in all")).toBeVisible();
  down = true;
  await page.getByRole("button", { name: "Refresh" }).click();
  await expect(page.getByText("The database could not be read. These figures are from")).toBeVisible();
  await expect(page.getByText("1,316 in all")).toBeVisible();
});

const at = new Date().toISOString();
const USAGE = (n: number) => ({ available: true, storage_enabled: true, totals: { calls: 1500, errors: 3, routes: 2, p95_ms: 480, p95_over_cap: false },
  daily: Array.from({ length: n }, (_, i) => ({ day: new Date(Date.UTC(2026, 11, 4 + i)).toISOString().slice(0, 10), count: i * 10 })),
  top: Array.from({ length: 12 }, (_, i) => ({ method: "GET", route: `/foods/${"search".repeat(i ? 1 : 12)}${i}`, calls: 1200 - i, errors: i ? 0 : 3, avg_ms: 90, p95_ms: 1480, error_rate: i ? 0 : 0.3, share: 80 })) });
const MONITORING = { available: true, storage_enabled: true, slow_ms: 2000, totals: { failed: 3, slow: 1, by_status: { 502: 1, 404: 2 } },
  failing_endpoints: [{ method: "POST", route: "/rag/ask", count: 3, statuses: { 502: 1, 404: 2 }, last_at: at }], slow_endpoints: [{ method: "GET", route: "/foods/lookup", count: 1, avg_ms: 3100, max_ms: 3100, last_at: at }],
  recent: [{ at, request_id: "0a1b2c3d-1111-2222-3333-444455556666", method: "POST", route: "/rag/ask", status: 502, duration_ms: 12, kind: "error" }] };
const HISTORY = { available: true, storage_enabled: true, uptime_pct: 99.3, coverage_pct: 100, current: { at, status: "healthy", stale: false },
  services: { api: { checks: 288, errors: 0, uptime_pct: 100, avg_ms: 4, p95_ms: 9, max_ms: 20, required: true }, groq: { checks: 288, errors: 2, uptime_pct: 99.3, avg_ms: 210, p95_ms: 400, max_ms: 900, required: true }, cohere: { checks: 0, errors: 0, uptime_pct: null, avg_ms: null, p95_ms: null, max_ms: null, required: true } },
  incidents: [{ started_at: "2027-01-01T20:00:00Z", ongoing: false, duration_minutes: 150, failing_services: ["groq"], detail: "groq: HTTP 503" }], daily: [{ day: "2027-01-01", checks: 288, healthy: 286, uptime_pct: 99.3 }] };
const ACTIVITY = { sources: { api_keys: true, packaged_reviews: true }, events: [
  { type: "packaged_rejected", at: "2027-01-01T22:30:00Z", actor: "me@example.org", subject: "Made-up crackers", detail: "Blurred label", ref: "7" },
  { type: "key_created", at: "2027-01-01T10:00:00Z", actor: null, subject: "Grace", detail: "role reviewer", ref: "2" }] };
const MORE: typeof BASE = { "GET /admin/usage": { body: { data: USAGE(7) } }, "GET /admin/monitoring": { body: { data: MONITORING } }, "GET /admin/health-history": { body: { data: HISTORY } }, "GET /admin/activity": { body: { data: ACTIVITY } } };

test("usage: routes, more of them, and another period", async ({ page }) => {
  await open(page, "#usage", MORE);
  await expect(page.getByText("3 failed (0.3%)")).toBeVisible();
  await expect(page.getByRole("article")).toHaveCount(10);
  await page.getByRole("button", { name: "Show more" }).click();
  await expect(page.getByRole("article")).toHaveCount(12);
  const asked = page.waitForRequest((r) => r.url().endsWith("/admin/usage?days=30"));
  await page.getByRole("button", { name: "30 days" }).click();
  await asked;
  await expect(page.getByRole("article")).toHaveCount(10);
});

test("a slow answer for the last period does not replace the new one", async ({ page }) => {
  await open(page, "#usage", MORE);
  await expect(page.getByRole("article")).toHaveCount(10);
  const answer = (calls: number) => ({ headers: { "Access-Control-Allow-Origin": "*" }, json: { data: { ...USAGE(7), totals: { calls, errors: 0, routes: 1, p95_ms: null, p95_over_cap: false } } } });
  let release = () => {};
  const held = new Promise<void>((done) => { release = done; });
  await page.route("**/admin/usage?days=30", async (r) => { if (r.request().method() === "OPTIONS") return r.fallback(); await held; await r.fulfill(answer(30)); });
  await page.route("**/admin/usage?days=1", (r) => (r.request().method() === "OPTIONS" ? r.fallback() : r.fulfill(answer(11))));
  await page.getByRole("button", { name: "30 days" }).click();
  await page.getByRole("button", { name: "Today" }).click();
  await expect(page.getByText("11Requests")).toBeVisible();
  release();
  await page.waitForTimeout(300);
  await expect(page.getByText("11Requests")).toBeVisible();
});

test("errors: what fails, what is slow, and the request id", async ({ page }) => {
  await open(page, "#errors", MORE);
  await expect(page.getByText("Failures by status: 404 ×2, 502 ×1.")).toBeVisible();
  await expect(page.getByText("up to 3.1 s")).toBeVisible();
  await expect(page.getByText("0a1b2c3d-1111-2222-3333-444455556666")).toBeVisible();
});

test("uptime: outages in Malawi time, and a stopped worker is noticed", async ({ page }) => {
  await open(page, "#uptime", MORE);
  await expect(page.getByText(/From 1 Jan, 22:00, for 2\.5 hours · groq: HTTP 503/)).toBeVisible();
  await expect(page.getByText("Set up, but not checked")).toBeVisible();
  await page.route("**/admin/health-history*", (r) => (r.request().method() === "OPTIONS" ? r.fallback() : r.fulfill({ headers: { "Access-Control-Allow-Origin": "*" }, json: { data: { ...HISTORY, current: { at: "2027-01-01T00:00:00Z", status: "healthy", stale: true } } } })));
  await page.getByRole("button", { name: "Refresh" }).click();
  await expect(page.getByText("the worker may have stopped")).toBeVisible();
});

test("figures that cannot be read are not shown as zero without a word", async ({ page }) => {
  await open(page, "#usage", { "GET /admin/usage": { body: { data: { ...USAGE(7), available: false, note: "route_usage is not readable. Run `make tables` on the server.", totals: { calls: 0, errors: 0, routes: 0, p95_ms: null, p95_over_cap: false }, top: [] } } } });
  await expect(page.getByText("route_usage is not readable.")).toBeVisible();
});

test("the open page's tab is in view, and every day's bar has the same width", async ({ page }) => {
  await open(page, "#actions", MORE);
  await expect(page.getByRole("link", { name: "Admin actions" })).toBeInViewport({ ratio: 1 });
  await page.route("**/admin/usage*", (r) => (r.request().method() === "OPTIONS" ? r.fallback() : r.fulfill({ headers: { "Access-Control-Allow-Origin": "*" }, json: { data: USAGE(30) } })));
  await page.getByRole("link", { name: "Usage" }).click();
  await expect(page.locator(".trend li")).toHaveCount(30);
  const sizes = await page.locator(".trend i").evaluateAll((all) => all.map((e) => { const box = e.getBoundingClientRect(); return [Math.round(box.width), Math.round(box.bottom)].join(); }));
  expect(new Set(sizes).size).toBeLessThanOrEqual(2); // widths may round either way
});

test("admin actions can be narrowed to one kind", async ({ page }) => {
  await open(page, "#actions", MORE);
  await expect(page.getByText("2 Jan, 00:30 · Blurred label · by me@example.org")).toBeVisible();
  await page.getByRole("button", { name: "Keys", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Grace" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Made-up crackers" })).toHaveCount(0);
});

for (const name of ["overview", "keys", "review", "usage", "errors", "uptime", "actions"]) {
  test(`${name} fits the screen`, async ({ page }) => {
    await open(page, `#${name}`, { ...MORE, "GET /admin/usage": { body: { data: USAGE(30) } }, "GET /packaged/pending": { body: { data: [{ ...FOOD, product_name: "x".repeat(80) }] } } });
    await expect(page.getByRole("button", { name: "Refresh" })).toBeEnabled();
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
  });
}
