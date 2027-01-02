import { readFileSync } from "node:fs";
import { expect, test, type Page } from "@playwright/test";
import { COLUMNS } from "../src/admin/food-fields";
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
const ACTIVITY = { sources: { api_keys: true, packaged_reviews: true, food_changes: true }, events: [
  { type: "food_changed", at: "2027-01-01T23:00:00Z", actor: "me@example.org", subject: "Made-up beans", detail: "iron_mg, kcal", ref: "9" },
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

const ABOUT = { population_groups: { under5: { label: "Children under 5" }, adult: { label: "Adults" } }, indicators: {
  stunting: { label: "Stunting (short for age)", population_groups: ["under5"] }, wasting: { label: "Wasting (thin)", population_groups: ["under5"] }, adult_overweight: { label: "Overweight or obesity (BMI)", population_groups: ["adult"] } } };
const INSIGHTS = { available: true, summary: { critical: 1, high: 0, medium: 0, info: 0, insights: 1, shown: 1 }, insights: [{ id: "h", type: "hotspot", priority: "critical", title: "Zomba: higher stunting among children under 5", detail: "66 of 120 screened (55%)", district: "Zomba", region: "Southern", confidence: "moderate", suggested_actions: ["Screen nearby areas"], research_questions: ["Did the sites change?"] }] };
const SUMMARY = { available: true, window: { from: "2026-02", to: "2027-01" }, data_caveat: "Programme data, not a survey.", national: [{ population_group: "under5", indicator: "stunting", label: "Stunting (short for age)", n: 900, prevalence_pct: 30.1, ci95_pct: [27, 33], who_band: "very high" }],
  data_quality: { records: 950, by_setting: { facility: 900, community: "<10" }, districts_reporting: 5, districts_total: 28, districts_without_enough_data: ["Likoma"], districts_reporting_in_under_half_of_months: [], months_in_window: 12, notes: [] } };
const HOT = { available: true, results: [{ label: "Stunting (short for age)", national: { n: 900, prevalence_pct: 30.1, ci95_pct: [27, 33], who_band: "very high" }, districts_compared: 5, hotspots: [{}], districts: [
  { district: "Zomba", region: "Southern", classification: "hotspot", n: 120, prevalence_pct: 55, ratio_to_national: 1.83 }, { district: "Chitipa", region: "Northern", classification: "suppressed" }] }] };
const TRENDS = { available: true, results: [{ series: Array.from({ length: 12 }, (_, i) => ({ month: `2026-${String(i + 1).padStart(2, "0")}`, ...(i === 3 ? { suppressed: true } : i === 4 ? { n: 0 } : { n: 50, prevalence_pct: 20 + i }) })), trend: { direction: "increasing", slope_pp_per_month: 1.2 } }] };
const JOB = { id: "11111111-2222-3333-4444-555555555555", file_name: "guide.pdf", source: "Made-up guide", context: "clinical", replace: false, status: "failed", chunk_count: null, attempts: 3, error: "No text found", created_at: at, updated_at: at };
const AUDIT = { resourceType: "Bundle", total: 1, entry: [{ resource: { id: "a", recorded: at, outcome: "4", outcomeDesc: "No scope", agent: [{ name: "Clinic app", network: { address: "192.0.2.1" } }], entity: [{ name: "POST /fhir/Condition/$diagnose" }] } }] };
Object.assign(MORE, { "GET /surveillance/reference": { body: { data: ABOUT } }, "GET /surveillance/insights": { body: { data: INSIGHTS } }, "GET /surveillance/summary": { body: { data: SUMMARY } }, "GET /surveillance/hotspots": { body: { data: HOT } }, "GET /surveillance/trends": { body: { data: TRENDS } },
  "GET /rag/jobs": { body: { data: [JOB], total: 1 } }, "GET /fhir/AuditEvent": { body: AUDIT } });

test("surveillance: what stands out, hidden counts, and another group", async ({ page }) => {
  await open(page, "#surveillance", MORE);
  await expect(page.getByText("Zomba: higher stunting among children under 5")).toBeVisible();
  await expect(page.getByText("Programme data, not a survey.")).toBeVisible();
  await expect(page.getByText("community <10")).toBeVisible(); // never the number itself
  await expect(page.getByRole("row", { name: /Chitipa hidden too few/ })).toBeVisible();
  await expect(page.getByText("Trend: increasing (+1.2 points a month).")).toBeVisible();
  await page.getByText("What to do and what to check").click();
  await expect(page.getByText("Screen nearby areas")).toBeVisible();
  const asked = page.waitForRequest((r) => r.url().includes("/hotspots?indicator=adult_overweight&population_group=adult"));
  await page.getByLabel("Group").selectOption("adult"); // stunting does not apply to adults
  await asked;
});

test("documents: a file is uploaded with its name and use", async ({ page }) => {
  const asked = await open(page, "#uploads", { ...MORE, "POST /rag/upload": { body: { data: {} } } });
  await page.getByLabel("Document", { exact: true }).setInputFiles({ name: "notes.txt", mimeType: "text/plain", buffer: Buffer.from("made-up notes") });
  await page.getByLabel("Name to cite it by").fill("Made-up notes 2027");
  await page.getByRole("button", { name: "Upload" }).click();
  await expect(page.getByText('"notes.txt" is in the queue.')).toBeVisible();
  const sent = asked.find((a) => a.path === "/rag/upload");
  expect(sent?.login).toBe("Bearer made-up-session");
  for (const part of ["Made-up notes 2027", "clinical", "made-up notes"]) expect(String(sent?.body)).toContain(part);
});

test("documents: a file that cannot be read is not sent", async ({ page }) => {
  const asked = await open(page, "#uploads", MORE);
  await page.getByLabel("Document", { exact: true }).setInputFiles({ name: "photo.jpg", mimeType: "image/jpeg", buffer: Buffer.from("x") });
  await page.getByRole("button", { name: "Upload" }).click();
  await expect(page.getByText("That kind of file can't be read.")).toBeVisible();
  expect(asked.some((a) => a.method === "POST")).toBe(false);
});

test("documents: a failed one can be tried again or removed", async ({ page }) => {
  const asked = await open(page, "#uploads", { ...MORE, "POST /rag/enqueue": { body: {} }, [`DELETE /rag/jobs/${JOB.id}`]: { body: {} } });
  await expect(page.getByText("No text found")).toBeVisible();
  await page.getByRole("button", { name: "Try guide.pdf again" }).click();
  await expect(page.getByText('"guide.pdf" is in the queue again.')).toBeVisible();
  expect(asked.find((a) => a.path === "/rag/enqueue")?.body).toEqual({ job_id: JOB.id });
  await page.getByRole("button", { name: "Remove guide.pdf from the list" }).click();
  await page.getByRole("button", { name: "Remove", exact: true }).click();
  await expect(page.getByText("Removed from the list.")).toBeVisible();
});

test("audit: search, and the reason when it is switched off", async ({ page }) => {
  await open(page, "#audit", MORE);
  await expect(page.getByText("Clinic app · 192.0.2.1")).toBeVisible();
  const asked = page.waitForRequest((r) => new URL(r.url()).searchParams.get("operation") === "$diagnose");
  await page.getByLabel("Route contains").fill("$diagnose");
  await page.getByRole("button", { name: "Search" }).click();
  await asked;
  await page.route("**/fhir/AuditEvent*", (r) => (r.request().method() === "OPTIONS" ? r.fallback() : r.fulfill({ status: 501, headers: { "Access-Control-Allow-Origin": "*" }, json: { issue: [{ diagnostics: "AuditEvent storage is not enabled on this deployment." }] } })));
  await page.getByRole("button", { name: "Refresh" }).click();
  await expect(page.getByText("AuditEvent storage is not enabled")).toBeVisible();
});

const GIFT = { ref: "cnr-0123456789abcdef01234567", created_at: "2027-01-01T08:00:00Z", amount: 5000, currency: "MWK", status: "paid", mode: "live", method: "Mobile Money", receipt: "123", paid_at: "2027-01-01T08:02:00Z" };
const GIFTS: typeof BASE = { "GET /admin/contributions": { body: { data: { open: true, webhook: false, totals: [{ currency: "MWK", amount: 25000, count: 3, last_30_days: 5000 }], contributions: [GIFT, { ...GIFT, ref: "cnr-1", amount: 700, mode: "test" }] } } } };

test("contributions: totals, test payments, and what is not set up", async ({ page }) => {
  await open(page, "#contributions", GIFTS);
  await expect(page.getByText("MWK 25,000")).toBeVisible();
  await expect(page.getByText("3 contributions, 5,000 in the last 30 days")).toBeVisible();
  await expect(page.getByText("paid, test")).toHaveCount(1);
  await expect(page.getByText("until PAYCHANGU_WEBHOOK_SECRET is set")).toBeVisible();
  const asked = page.waitForRequest((r) => new URL(r.url()).searchParams.get("status") === "failed");
  await page.getByRole("button", { name: "Failed", exact: true }).click();
  await asked;
});

for (const name of ["overview", "keys", "review", "usage", "errors", "uptime", "actions", "surveillance", "uploads", "audit", "foods", "contributions"]) {
  test(`${name} fits the screen`, async ({ page }) => {
    await open(page, `#${name}`, { ...MORE, ...GIFTS, "GET /admin/usage": { body: { data: USAGE(30) } }, "GET /packaged/pending": { body: { data: [{ ...FOOD, product_name: "x".repeat(80) }] } } });
    await expect(page.getByRole("button", { name: "Refresh" })).toBeEnabled();
    await expect(page.getByText("Loading")).toHaveCount(0);
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
  });
}

test("NutriMind's ratings show the worst first when asked", async ({ page }) => {
  const rated = (rating: string, question: string, reason = "") => ({ fid: question, created_at: "2026-12-30T00:00:00Z", rating, reason, mode: "both", question, answer: "Made-up <b>answer</b>" });
  const data = { up: 3, down: 1, reasons: { unclear: 1 }, ratings: [rated("up", "Good one?"), rated("down", "Bad one?", "unclear")] };
  const asked = await open(page, "#ratings", { "GET /admin/feedback": { body: { data } } });
  await expect(page.getByText("75%")).toBeVisible();
  await expect(page.getByText("Why they were bad: Unclear 1.")).toBeVisible();
  await page.getByText("The answer").first().click();
  await expect(page.getByText("Made-up <b>answer</b>").first()).toBeVisible();
  await page.getByRole("button", { name: "Bad", exact: true }).click();
  await expect.poll(() => asked.filter((a) => a.path === "/admin/feedback").length).toBe(2);
});

const MAIZE = { id: 5, food_name: "Made-up porridge", category: "Cereals", measure: "1 cup (250 g)", weight_g: 250, kcal: 100, kj: 418, protein_g: 2, carbs_g: 21, fat_g: 0.9, iron_mg: 1.5, mfct_code: "M1" };
const FOODS: typeof BASE = { "GET /foods/local-categories": { body: { data: [{ name: "Cereals", count: 2 }] } }, "GET /foods": { body: { count: 1, data: [MAIZE] } }, "GET /foods/5": { body: { data: MAIZE } } };
const openFood = async (page: Page) => { await page.getByRole("button", { name: /^Made-up porridge/ }).click(); await expect(page.getByRole("heading", { name: "Made-up porridge" })).toBeVisible(); };

test("foods: only what was changed is sent, and an emptied value is unknown, not 0", async ({ page }) => {
  const asked = await open(page, "#foods", { ...FOODS, "PATCH /foods/5": { body: { data: MAIZE } } });
  await page.getByLabel("Name contains").fill("porridge");
  await openFood(page);
  await expect(page.getByRole("button", { name: "Save changes" })).toBeDisabled();
  await page.getByLabel("Protein, g").fill("2.50");
  await page.getByText("Minerals").click();
  await page.getByLabel("Iron, mg").fill("");
  await page.getByLabel("Zinc, mg").fill("0");
  await page.getByRole("button", { name: "Save changes" }).click();
  await expect(page.getByText('"Made-up porridge" is saved.')).toBeVisible();
  expect(asked.find((a) => a.method === "PATCH")?.body).toEqual({ protein_g: 2.5, iron_mg: null, zinc_mg: 0 });
  await expect(page.getByLabel("Name contains")).toHaveValue("porridge"); // the search is still there
});

test("foods: slips are pointed out, and a negative value is not sent", async ({ page }) => {
  const asked = await open(page, "#foods", FOODS);
  await openFood(page);
  await expect(page.getByText("Please check")).toHaveCount(0);
  await page.getByLabel("Energy, kcal").fill("1000");
  await expect(page.getByText("1000 kcal is about 4184 kJ, not 418 kJ.")).toBeVisible();
  await expect(page.getByText(/add up to about 100 kcal, not 1000 kcal/)).toBeVisible();
  await page.getByLabel("Weight of that measure").fill("200");
  await expect(page.getByText("The measure says 250 g")).toBeVisible();
  await page.getByText("Minerals").click();
  await page.getByLabel("Iron, mg").fill("-1");
  await page.getByText("Minerals").click(); // a closed part opens to show what is wrong
  await page.getByRole("button", { name: "Save changes" }).click();
  await expect(page.getByLabel("Iron, mg")).toBeVisible();
  expect(asked.some((a) => a.method === "PATCH")).toBe(false);
  await page.getByRole("button", { name: "Back to the list" }).click();
  await page.getByRole("button", { name: "Keep editing" }).click();
  await expect(page.getByLabel("Energy, kcal")).toHaveValue("1000");
});

test("foods: adding one that is there already asks first", async ({ page }) => {
  const asked = await open(page, "#foods", { ...FOODS, "POST /foods": { body: { data: MAIZE } } });
  await page.getByRole("button", { name: "Add a food" }).click();
  await page.getByLabel("Name", { exact: true }).fill(" made-up Porridge ");
  await page.getByRole("combobox", { name: "Category" }).fill("Porridges");
  await expect(page.getByText("This will be a new category.")).toBeVisible();
  await page.getByRole("button", { name: "Add food" }).click();
  await expect(page.getByText("This food is already there")).toBeVisible();
  expect(asked.some((a) => a.method === "POST")).toBe(false);
  await page.getByRole("button", { name: "Add anyway" }).click();
  await expect(page.getByText('"made-up Porridge" is added.')).toBeVisible();
  expect(asked.filter((a) => a.method === "POST").map((a) => a.body)).toEqual([{ food_name: "made-up Porridge", category: "Porridges" }]);
});

test("foods: deleting asks first, and what the API refuses is shown", async ({ page }) => {
  let refuse = true;
  const asked = await open(page, "#foods", { ...FOODS, "DELETE /foods/5": () => (refuse ? { status: 502, body: { message: "Query failed" } } : { body: {} }) });
  await openFood(page);
  await page.getByRole("button", { name: "Delete food" }).click();
  expect(asked.some((a) => a.method === "DELETE")).toBe(false);
  await page.getByRole("button", { name: "Delete", exact: true }).click();
  await expect(page.getByText("Query failed")).toBeVisible();
  refuse = false;
  await page.getByRole("button", { name: "Delete food" }).click();
  await page.getByRole("button", { name: "Delete", exact: true }).click();
  await expect(page.getByText('"Made-up porridge" is deleted.')).toBeVisible();
});

test("foods: every box is a column of the table, and every column has a box", () => {
  const sql = readFileSync("../../infra/sql/foods.sql", "utf8").split("public.foods (")[1]!.split(");")[0]!;
  const columns = [...sql.matchAll(/^ {2}(\w+) +(text|numeric)/gm)].map((m) => m[1]!);
  expect([...COLUMNS].sort()).toEqual(columns.sort());
});

test("foods: the form fits the screen", async ({ page }) => {
  await open(page, "#foods", FOODS);
  await openFood(page);
  for (const part of ["Minerals", "Vitamins", "Other values", "Where the values come from"]) await page.getByText(part).click();
  expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
});

const PAST = { id: 9, at: "2027-01-01T23:00:00Z", food_id: 5, food_name: "Made-up porridge", action: "changed", actor: "me@example.org", before: { iron_mg: null, kcal: 90 }, after: { iron_mg: 1.5, kcal: 100 }, undoes: null, can_undo: true };
const CHANGES = { changes: [{ ...PAST, id: 11, action: "deleted", food_name: "Made-up cassava", before: { id: 6, kcal: 1 }, after: null }, PAST, { ...PAST, id: 8, can_undo: false, undoes: 7 }], has_more: false };

test("admin actions: a changed food says what changed, and can be put back", async ({ page }) => {
  let undone = false;
  const asked = await open(page, "#actions", { ...MORE, "GET /admin/food-changes": () => ({ body: { data: { ...CHANGES, changes: CHANGES.changes.map((c) => ({ ...c, can_undo: c.can_undo && !undone })) } } }), "POST /admin/food-changes/9/undo": () => { undone = true; return { body: { data: {} } }; }, "POST /admin/food-changes/11/undo": { status: 409, body: { message: "This can't be undone" } } });
  await expect(page.getByText("Iron, mg; Energy, kcal")).toBeVisible();
  await page.getByRole("button", { name: "Foods", exact: true }).click();
  await expect(page.getByRole("article").nth(1)).toContainText("Energy, kcal: 90 → 100Iron, mg: not known → 1.5");
  await expect(page.getByRole("button", { name: "Put the old values back" })).toHaveCount(1);
  await page.getByRole("button", { name: "Bring it back" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Bring it back" }).click();
  await expect(page.getByText("This can't be undone")).toBeVisible();
  await page.getByRole("button", { name: "Put the old values back" }).click();
  await expect(page.getByRole("dialog")).toContainText("this puts back: Energy, kcal: 90; Iron, mg: not known. Its other values stay.");
  expect(asked.some((a) => a.path.endsWith("/9/undo"))).toBe(false);
  await page.getByRole("dialog").getByRole("button", { name: "Put back" }).click();
  await expect(page.getByText('The old values of "Made-up porridge" are back.')).toBeVisible();
  await expect(page.getByRole("button", { name: "Put the old values back" })).toHaveCount(0);
  expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
});

test("foods: the history is of the open food, and waits for what is not saved", async ({ page }) => {
  const asked = page.waitForRequest((r) => r.url().endsWith("/admin/food-changes?limit=20&offset=0&food=5"));
  await open(page, "#foods", { ...FOODS, "GET /admin/food-changes": { body: { data: { changes: [PAST], has_more: false } } }, "POST /admin/food-changes/9/undo": { body: { data: {} } } });
  await openFood(page);
  await page.getByText("History of this food").click();
  await asked;
  const button = page.getByRole("button", { name: "Put the old values back" });
  await page.getByLabel("Protein, g").fill("3");
  await expect(button).toBeDisabled();
  await page.getByLabel("Protein, g").fill("2");
  await button.click();
  await page.getByRole("dialog").getByRole("button", { name: "Put back" }).click();
  await expect(page.getByText('The old values of "Made-up porridge" are back.')).toBeVisible();
  await expect(page.getByRole("button", { name: "Add a food" })).toBeVisible();
});
