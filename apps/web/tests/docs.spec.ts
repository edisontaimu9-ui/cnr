import { existsSync, readdirSync, readFileSync } from "node:fs";
import { expect, test, type Page } from "@playwright/test";
import { api, signedIn, type Answer } from "./api";

const SPEC = JSON.parse(readFileSync("public/openapi.json", "utf8"));
const OK: Record<string, Answer> = { "GET /foods": { body: { status: "success", data: [] } }, "GET /health": { body: { status: "healthy", services: { database: { status: "ok" }, groq: { status: "not_configured" } } } } };
const html = (path: string) => readFileSync(`dist${path}index.html`, "utf8");
const pages = (from = "/"): string[] => readdirSync(`dist${from}`, { withFileTypes: true }).flatMap((f) => (f.isDirectory() ? pages(`${from}${f.name}/`) : f.name === "index.html" ? [from] : []));

test("every route has a page, and every link on every page leads somewhere", () => {
  const all = pages();
  const routes = Object.values(SPEC.paths as Record<string, object>).reduce((n, ops) => n + Object.keys(ops).length, 0);
  expect(all.filter((p) => p.startsWith("/api/"))).toHaveLength(routes);
  const ids = new Map(all.map((p) => [p, new Set([...html(p).matchAll(/ id="([^"]+)"/g)].map((m) => m[1]))]));
  const broken: string[] = [];
  for (const from of all) {
    for (const [, link = ""] of html(from).matchAll(/<a [^>]*href="([^"]+)"/g)) {
      if (/^(https:|mailto:)/.test(link)) continue;
      const [path, anchor] = link.replace(/&amp;/g, "&").split("#");
      const to = path || from;
      if (!(ids.has(to) ? !anchor || ids.get(to)!.has(anchor) : existsSync(`dist${to}`))) broken.push(`${from} -> ${link}`);
    }
  }
  expect(broken).toEqual([]);
  for (const [path] of JSON.parse(readFileSync("dist/search.json", "utf8"))) expect(all).toContain(path);
});

test("no admin route, and nothing about how it is run, is on the website", () => {
  const admin = JSON.parse(readFileSync("../api/src/cnr_api/auth/admin_openapi.json", "utf8"));
  const text = pages().filter((p) => /^\/(docs|api)\//.test(p)).map(html).join("\n") + readFileSync("dist/search.json", "utf8");
  for (const [path, ops] of Object.entries(admin.paths as Record<string, object>)) for (const method of Object.keys(ops)) expect(text).not.toContain(`${method.toUpperCase()} ${path}<`);
  for (const word of ["/admin/", "upabase", "root key", "README", "x-webhook-secret"]) expect(text).not.toContain(word);
  expect(existsSync("dist/api/delete-foods-id/index.html")).toBe(false);
});

for (const path of ["/docs/getting-started/", "/docs/endpoints/", "/docs/authentication/", "/docs/examples/foods/", "/docs/schemas/", "/docs/errors/", "/docs/integrations/fhir/", "/docs/api-reference/", "/docs/api-reference/growth/", "/api/get-foods-id-convert/", "/api/post-care-plan-adime/", "/api/post-fhir-observation-evaluate-growth/"]) {
  test(`${path} fits the screen`, async ({ page }) => {
    const errors: string[] = [];
    page.on("pageerror", (e) => errors.push(e.message));
    await api(page, OK);
    await page.goto(path);
    await expect(page.getByRole("searchbox")).toBeVisible();
    await page.waitForLoadState("networkidle");
    await expect(page.getByRole("heading", { level: 1 })).toHaveCount(1);
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
    expect(errors).toEqual([]);
  });
}

test("the search finds routes and guides, and Enter opens the first", async ({ page }) => {
  await api(page, OK);
  await page.goto("/docs/getting-started/");
  await expect(page.getByRole("searchbox")).toBeVisible();
  await page.keyboard.press("/");
  await page.keyboard.type("compare foods");
  await expect(page.getByRole("search").getByRole("link").first()).toContainText("GET /foods/compare");
  await page.getByRole("searchbox").fill("zzzz");
  await expect(page.getByText("Nothing has all of these words.")).toBeVisible();
  await page.getByRole("searchbox").fill("delete foods");
  await expect(page.getByRole("search").getByText("DELETE /foods")).toHaveCount(0);
  await page.getByRole("searchbox").fill("batches");
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/docs\/integrations\/batching\/$/);
});

test("the chosen language stays, on this page and the next", async ({ page }) => {
  await api(page, OK);
  await page.goto("/docs/examples/foods/");
  await page.getByRole("button", { name: "Python" }).first().click();
  await expect(page.getByText("import requests")).toHaveCount(3);
  await page.goto("/api/post-meals-analyze/");
  await expect(page.locator(".samples pre")).toContainText('"meal_type": "lunch"');
});

async function asking(page: Page, path: string, answer: Answer) {
  const asked: { url: string; login?: string; body: string | null }[] = [];
  await api(page, OK);
  await page.route("http://api.test/**", (r) => {
    const headers = { "Access-Control-Allow-Origin": "*", "Access-Control-Allow-Headers": "*", "Access-Control-Allow-Methods": "*" };
    if (r.request().method() === "OPTIONS") return r.fulfill({ status: 204, headers });
    asked.push({ url: r.request().url(), login: r.request().headers().authorization, body: r.request().postData() });
    return r.fulfill({ status: answer.status ?? 200, headers, json: answer.body });
  });
  await page.goto(path);
  return asked;
}
const send = (page: Page) => page.getByRole("button", { name: "Send", exact: true }).click();

test("try it: a key is asked for, used, and kept only in this tab", async ({ page }) => {
  const asked = await asking(page, "/api/get-foods-id-convert/", { status: 404, body: { message: "Made-up refusal" } });
  await send(page);
  await expect(page.getByText("This route needs an API key.")).toBeVisible();
  expect(asked).toEqual([]);
  await page.getByLabel("API key").fill(" cnr_made_up ");
  await page.getByLabel("id (required)").fill("a/b");
  await send(page);
  await expect(page.getByLabel("The answer")).toContainText("Made-up refusal");
  expect(asked[0]!.url).toContain("http://api.test/foods/a%2Fb/convert");
  expect(asked[0]!.login).toBe("Bearer cnr_made_up");
  expect(await page.evaluate(() => JSON.stringify({ ...localStorage }))).not.toContain("cnr_made_up");
  await page.goto("/api/get-foods-compare/");
  await expect(page.getByLabel("API key")).toHaveValue("cnr_made_up");
});

test("try it: some work without a key, and some need none", async ({ page }) => {
  const asked = await asking(page, "/api/post-meals-analyze/", { body: { status: "success" } });
  await page.getByLabel("Body").fill("{");
  await send(page);
  await expect(page.getByText("The body is not valid JSON")).toBeVisible();
  await page.getByLabel("Body").fill('{"ingredients": []}');
  await send(page);
  await expect(page.getByLabel("The answer")).toBeVisible();
  expect(asked).toEqual([{ url: "http://api.test/p/meals/analyze", login: undefined, body: '{"ingredients": []}' }]);
  await page.goto("/api/get-health/");
  await expect(page.getByLabel("API key")).toHaveCount(0);
  await send(page);
  await expect.poll(() => asked[1]?.url).toBe("http://api.test/health");
});

test("getting started says whether the API is working", async ({ page }) => {
  await api(page, OK);
  await page.goto("/docs/getting-started/");
  await expect(page.getByText("Everything needed is working")).toBeVisible();
  await expect(page.getByText("database")).toHaveCount(0); // what it is made of is for the admin pages
});

test("the admin pages list what the website leaves out, with a command that holds no key", async ({ page }) => {
  await signedIn(page);
  const data = JSON.parse(readFileSync("../api/src/cnr_api/auth/admin_openapi.json", "utf8"));
  const asked = await api(page, { "GET /auth/user": { body: { user: { email: "me@example.org", admin: true } } }, "GET /admin/routes": { body: { data } } });
  await page.goto("/admin/#routes");
  await page.getByLabel("Find a route").fill("foods id");
  await page.getByRole("button", { name: "Deletes" }).click();
  await page.locator("summary", { hasText: "/foods/{id}" }).click();
  await expect(page.getByText("This deletes, and can't be undone.")).toBeVisible();
  const code = page.locator("details[open] pre");
  await expect(code).toContainText('curl -X DELETE "http://api.test/foods/ID"');
  await expect(code).toContainText("Bearer $CNR_KEY");
  await expect(page.getByRole("button", { name: /^(Send|Try)/ })).toHaveCount(0);
  expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
  expect(asked.every((a) => a.method === "GET")).toBe(true);
});
