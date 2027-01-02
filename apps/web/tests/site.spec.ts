import { expect, test, type Page } from "@playwright/test";
import { api, type Answer } from "./api";

const PAGES = ["/", "/submit/", "/support/", "/legal/privacy/", "/legal/terms/", "/legal/data-sources/", "/legal/disclaimer/", "/offline.html", "/404.html"];
const FOOD = { status: "success", source: "local", data: { food_name: "Made-up <b>nsima</b>", measure: "1 chunk (200g)", category: "Staples", energy_kcal: 123, protein_g: 2.6, iron_mg: null } };
const BASE: Record<string, Answer | (() => Answer)> = { "GET /health": { body: { status: "healthy" } }, "GET /p/numbers": { body: { data: { foods: 1316, growth: 20000, life_stages: 22 } } }, "GET /p/foods/lookup": { body: FOOD }, "GET /p/support": { body: { data: { open: true } } } };

async function open(page: Page, path: string, more: typeof BASE = {}, settings = {}) {
  const asked = await api(page, { ...BASE, ...more });
  await page.route("**/config.json", (r) => r.fulfill({ json: { api: "http://api.test", contact: "hello@example.org", ...settings } }));
  await page.goto(path);
  return asked;
}

test.describe("without JavaScript", () => {
  test.use({ javaScriptEnabled: false });
  for (const path of PAGES) {
    test(`${path} can be read`, async ({ page }) => {
      await page.goto(path);
      await expect(page.getByRole("heading", { level: 1 })).toHaveCount(1);
      await expect(page).toHaveTitle(/Chakudya Nutrition Registry/);
      await expect(page.locator('meta[name="description"]')).toHaveAttribute("content", /.{30}/);
      await expect(page.locator('link[rel="canonical"]')).toHaveCount(path.endsWith(".html") ? 0 : 1);
      await expect(page.getByRole("contentinfo").getByRole("link", { name: "Privacy Policy" })).toBeVisible();
      await expect(page.locator('a[href*="edisontaimu9-ui/cnr"]')).toHaveCount(0); // the code will be private
    });
  }
});

for (const path of PAGES) {
  test(`${path} fits the screen and every link in it leads somewhere`, async ({ page }) => {
    const errors: string[] = [];
    page.on("pageerror", (e) => errors.push(e.message));
    await open(page, path);
    await expect(page.getByRole("button", { name: /theme/ })).toBeVisible();
    await page.waitForLoadState("networkidle");
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
    const links = await page.locator("a[href]").evaluateAll((all) => [...new Set(all.map((a) => a.getAttribute("href")!))]);
    for (const link of links) {
      if (link.startsWith("#")) await expect(page.locator(link)).toHaveCount(1);
      else if (link.startsWith("/")) expect((await page.request.get(link)).status(), link).toBe(200);
      else expect(link).toMatch(/^(https:|mailto:)/);
    }
    expect(errors).toEqual([]);
  });
}

test("the home page counts what there is, and looks up a food", async ({ page }) => {
  const asked = await open(page, "/");
  await expect(page.getByText("1,316")).toBeVisible();
  await expect(page.getByText("renal foods")).toHaveCount(0); // not counted, so not shown
  await expect(page.getByTitle("The API is working")).toHaveCount(1);
  await page.getByRole("button", { name: "beans" }).click();
  await expect(page.getByRole("heading", { name: "Made-up <b>nsima</b>" })).toBeVisible();
  await expect(page.getByText("123 kcal")).toBeVisible();
  await expect(page.locator(".label").getByText("Iron")).toHaveCount(0);
  expect(asked.filter((a) => a.path === "/p/foods/lookup")).toHaveLength(1);
});

test("a food that is not there, and a source that must be named", async ({ page }) => {
  let n = 0;
  await open(page, "/", { "GET /p/foods/lookup": () => (n++ ? { body: { ...FOOD, attribution: "Powered by fatsecret" } } : { status: 404, body: { message: "x" } }) });
  await page.getByLabel("Food", { exact: true }).fill("zzz");
  await page.getByRole("button", { name: "Look it up" }).click();
  await expect(page.getByText("Nothing is called “zzz”.")).toBeVisible();
  await page.getByRole("button", { name: "rice" }).click();
  await expect(page.getByText("Powered by fatsecret")).toBeVisible();
});

test("old links with a hash still lead to their page", async ({ page }) => {
  await open(page, "/#/legal/terms");
  await expect(page).toHaveURL(/\/legal\/terms\/$/);
});

test("the email address comes from the server, and not from the code", async ({ page }) => {
  await open(page, "/legal/privacy/");
  await expect(page.getByRole("link", { name: "hello@example.org" }).first()).toBeVisible();
  await open(page, "/legal/privacy/", {}, { contact: "" });
  await expect(page.getByText("@")).toHaveCount(0);
});

test("photos: the barcode is read, and both are sent", async ({ page }) => {
  const asked = await open(page, "/submit/", { "POST /p/packaged/scan": { body: { status: "success", needs_review: true } } });
  await page.locator('input[data-from="gallery"]').setInputFiles(["public/images/nutrimind-mark-96.png", "tests/nutrimind/barcode.png"]);
  await expect(page.getByText("2 of 5 photos")).toBeVisible({ timeout: 20_000 });
  await expect(page.getByLabel("Barcode (required)")).toHaveValue("5901234123457");
  await page.getByRole("button", { name: "Submit for review" }).click();
  await expect(page.getByText("Thank you, your food was submitted")).toBeVisible();
  await expect(page.getByText("a reviewer will look closely")).toBeVisible();
  const sent = asked.find((a) => a.path === "/p/packaged/scan")!.body as { images: string[]; barcode: string; website: string };
  expect([sent.images.length, sent.barcode, sent.website]).toEqual([2, "5901234123457", ""]);
  for (const image of sent.images) expect(image).toMatch(/^data:image\/jpeg;base64,[A-Za-z0-9+/]+={0,2}$/);
});

test("photos: what was typed stays, and a wrong barcode is stopped", async ({ page }) => {
  const asked = await open(page, "/submit/", { "POST /p/packaged/scan": { status: 422, body: { message: "Couldn't read a nutrition label in that photo." } } });
  const submit = page.getByRole("button", { name: "Submit for review" });
  await submit.click();
  await expect(page.getByText("Add at least one photo")).toBeVisible();
  await page.getByLabel("Barcode (required)").fill("5901234123458");
  await page.locator('input[data-from="gallery"]').setInputFiles("tests/nutrimind/barcode.png");
  await expect(page.getByText("1 of 5 photos")).toBeVisible({ timeout: 20_000 });
  await expect(page.getByLabel("Barcode (required)")).toHaveValue("5901234123458");
  await submit.click();
  await expect(page.getByText("That barcode doesn't look right.")).toBeVisible();
  expect(asked.some((a) => a.method === "POST")).toBe(false);
  await page.getByLabel("Barcode (required)").fill("5901 2341 23457");
  await submit.click();
  await expect(page.getByText("Couldn't read a nutrition label")).toBeVisible();
  await page.getByRole("button", { name: "Remove photo 1" }).click();
  await expect(page.getByText("0 of 5 photos")).toBeVisible();
});

test("typed in: numbers are numbers, and a serving needs its size", async ({ page }) => {
  const asked = await open(page, "/submit/", { "POST /p/packaged/submit": { body: { status: "success", needs_review: false } } });
  await page.getByRole("button", { name: "Type it in" }).click();
  await page.getByLabel("Product name").fill("Made-up crackers");
  await page.getByLabel("Barcode (required)").fill("1234-5678");
  await page.getByLabel("The label's values are per").selectOption("serving");
  await page.getByLabel("Energy (kcal)").fill("lots");
  await page.getByLabel("Protein (g)").fill("3,5");
  await page.getByRole("button", { name: "Submit for review" }).click();
  expect(asked.some((a) => a.method === "POST")).toBe(false); // the browser asks for the serving size
  await page.getByLabel("Serving size").fill("30g");
  await page.getByRole("button", { name: "Submit for review" }).click();
  await expect(page.getByText("Energy (kcal) must be a number.")).toBeVisible();
  await page.getByLabel("Energy (kcal)").fill("120");
  await page.getByRole("button", { name: "Submit for review" }).click();
  await expect(page.getByText("It will appear after a review.")).toBeVisible();
  expect(asked.find((a) => a.method === "POST")!.body).toMatchObject({ product_name: "Made-up crackers", barcode: "12345678", per: "serving", serving_size: "30g", energy_kcal: 120, protein_g: 3.5, fat_g: "", website: "" });
  await page.getByRole("button", { name: "Submit another" }).click();
  await expect(page.getByRole("button", { name: "Type it in" })).toBeVisible();
});

test("support: the amount is checked, and the person goes to the payment page", async ({ page }) => {
  await page.route("https://checkout.test/**", (r) => r.fulfill({ body: "paying", contentType: "text/html" }));
  const asked = await open(page, "/support/", { "POST /p/support/pay": { body: { data: { checkout_url: "https://checkout.test/x" } } } });
  await page.getByLabel("Amount (MWK)").fill("100");
  await page.getByRole("button", { name: "Contribute MWK 100", exact: true }).click();
  await expect(page.getByText("at least MWK 500", { exact: false }).first()).toBeVisible();
  await page.getByRole("button", { name: "MWK 10,000", exact: true }).click();
  await page.getByRole("button", { name: "Contribute MWK 10,000" }).click();
  await expect(page).toHaveURL("https://checkout.test/x");
  expect(asked.filter((a) => a.method === "POST").map((a) => a.body)).toEqual([{ amount: 10000, currency: "MWK", name: "", email: "" }]);
});

test("support: why a payment could not be started is said, and it can be tried again", async ({ page }) => {
  await open(page, "/support/", { "POST /p/support/pay": { status: 502, body: { message: "The payment service did not answer." } } });
  await page.getByRole("button", { name: "Contribute MWK 5,000" }).click();
  await expect(page.getByText("The payment service did not answer.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Contribute MWK 5,000" })).toBeEnabled();
});

const REF = "cnr-0123456789abcdef01234567";
for (const [states, says, times] of [[["waiting", "paid"], "The payment was received.", 2], [["failed"], "did not go through", 1], [["waiting"], "has not confirmed the payment yet", 6], [[], "We could not confirm that payment.", 1]] as const) {
  test(`support: coming back to a payment that is ${states.join(", then ") || "not ours"}`, async ({ page }) => {
    await page.clock.install();
    let n = 0;
    const asked = await open(page, `/support/?tx_ref=${REF}&status=success`, { "POST /p/support/check": () => (states.length ? { body: { data: { state: states[Math.min(n++, states.length - 1)] } } } : { status: 404, body: { message: "We don't know that payment." } }) });
    for (let i = 0; i < 8; i++) { await page.waitForLoadState("networkidle"); await page.clock.runFor(4000); }
    await expect(page.getByText(says)).toBeVisible();
    await expect(page).toHaveURL(/\/support\/$/);
    expect(asked.filter((a) => a.method === "POST").map((a) => a.body)).toEqual(Array(times).fill({ ref: REF }));
  });
}

test("support: when contributions are off, it says so", async ({ page }) => {
  await open(page, "/support/", { "GET /p/support": { body: { data: { open: false } } } });
  await expect(page.getByText("Contributions can't be taken here right now.")).toBeVisible();
});
