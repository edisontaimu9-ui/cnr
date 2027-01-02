import { existsSync, readFileSync } from "node:fs";
import { expect, test, type Page } from "@playwright/test";
import { keeps, kind } from "../src/app/rules";

test.use({ serviceWorkers: "allow" });

/** Opens a page, and waits until the service worker has saved its list and is in charge. */
async function started(page: Page) {
  await page.goto("/");
  await page.evaluate(async () => { await navigator.serviceWorker.ready; if (!navigator.serviceWorker.controller) await new Promise((r) => navigator.serviceWorker.addEventListener("controllerchange", r, { once: true })); });
}

test("the manifest and llms.txt point at things that are there", () => {
  const file = (path: string) => existsSync(`dist${path.split("#")[0]}${/\/(#.*)?$/.test(path) ? "index.html" : ""}`);
  const app = JSON.parse(readFileSync("dist/manifest.json", "utf8"));
  for (const path of [app.start_url, ...app.icons.map((i: { src: string }) => i.src), ...app.shortcuts.map((s: { url: string }) => s.url)]) expect(file(path), path).toBe(true);
  const image = readFileSync("dist/nutrimind/index.html", "utf8").match(/og:image" content="https:\/\/chakudya\.xyz([^"]+)/)![1]!;
  expect(file(image), image).toBe(true);
  const links = [...readFileSync("dist/llms.txt", "utf8").matchAll(/\]\(https:\/\/chakudya\.xyz([^)]+)\)/g)].map((m) => m[1]!);
  expect(links.length).toBeGreaterThan(25);
  for (const link of links) expect(file(link), link).toBe(true);
});

test("nothing private is ever saved", () => {
  const url = (path: string) => new URL(path, "https://chakudya.xyz");
  for (const path of ["/", "/docs/errors/", "/api/get-foods/", "/legal/terms/", "/nutrimind/"]) expect(keeps(url(path)), path).toBe(true);
  for (const path of ["/account/", "/admin/", "/lab/", "/support/?tx_ref=x", "/account/?code=x", "/anything"]) expect(keeps(url(path)), path).toBe(false);
  for (const path of ["/lab/api/v1/me", "/config.json", "/admin/x", "/openapi.json"]) expect(kind(path), path).toBe("other");
});

test("without a connection, guides and pages opened before can be read", async ({ page, context }) => {
  await started(page);
  await page.goto("/api/get-foods-compare/");
  await page.goto("/account/");
  await context.setOffline(true);
  await page.goto("/docs/errors/"); // never opened, but guides are saved at once
  await expect(page.getByRole("heading", { level: 1, name: "Errors" })).toBeVisible();
  await expect(page.getByRole("button", { name: /theme/ })).toBeVisible(); // its script and style are there too
  await page.goto("/docs/examples/foods/");
  await page.getByRole("button", { name: "Python" }).first().click();
  await page.getByRole("searchbox").fill("batches");
  await expect(page.getByRole("link", { name: /^Batches/ }).first()).toBeVisible();
  await page.goto("/api/get-foods-compare/");
  await expect(page.getByText("/foods/compare").first()).toBeVisible();
  await page.goto("/nutrimind/");
  await expect(page.getByRole("heading", { name: "NutriMind", exact: true })).toBeVisible();
  expect(await page.locator(".nm-hello img").evaluate((i: HTMLImageElement) => i.decode().then(() => i.naturalWidth))).toBeGreaterThan(0);
  for (const path of ["/api/get-dri/", "/account/"]) {
    await page.goto(path);
    await expect(page.getByRole("heading", { name: "You are offline" })).toBeVisible();
  }
});

test("a new version takes the place of everything saved before", async ({ page }) => {
  await page.goto("/legal/terms/");
  await page.evaluate(() => caches.open("cnr-docs-old").then((c) => c.put("/old", new Response("x"))));
  await started(page);
  await expect.poll(() => page.evaluate(() => caches.keys())).toEqual([expect.stringMatching(/^chakudya-[0-9a-f]{12}$/)]);
});

test("the app is offered where the browser can install it", async ({ page }) => {
  await page.goto("/");
  const button = page.getByRole("button", { name: "Install the app" });
  await expect(button).toHaveCount(0);
  await page.evaluate(() => { const offer = Object.assign(new Event("beforeinstallprompt"), { prompt: () => { document.title = "asked"; return Promise.resolve(); } }); dispatchEvent(offer); });
  await button.click();
  await expect(page).toHaveTitle("asked");
  await expect(button).toHaveCount(0);
});
