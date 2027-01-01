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

for (const name of ["overview", "keys", "review"]) {
  test(`${name} fits the screen`, async ({ page }) => {
    await open(page, `#${name}`, { "GET /packaged/pending": { body: { data: [{ ...FOOD, product_name: "x".repeat(80) }] } } });
    await expect(page.getByRole("button", { name: "Refresh" })).toBeEnabled();
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
  });
}
