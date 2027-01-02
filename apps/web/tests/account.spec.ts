import { expect, test } from "@playwright/test";
import { api, signedIn, type Answer } from "./api";

const SESSION = { token: "made-up-session", expires_in: 3600, user: { email: "me@example.org" } };
const KEY = { id: 1, label: "Clinic <b>app</b>", key_prefix: "cnr_ab12", created_at: "2026-12-31T23:30:00Z", last_used_at: null, usage: { today: 1, last_7_days: 1200 } };

const keys = (...data: unknown[]): Answer => ({ body: { email: "me@example.org", max_keys: 3, data } });

test("sign in, see the keys, sign out", async ({ page }) => {
  const asked = await api(page, { "POST /auth/login": { body: SESSION }, "GET /developer/keys": keys(KEY), "POST /auth/logout": { body: {} } });
  await page.goto("/account/");
  await page.getByLabel("Email").fill("me@example.org");
  await page.getByLabel("Password", { exact: true }).fill("long enough");
  await page.locator("form").getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: "Clinic <b>app</b>" })).toBeVisible(); // text, not markup
  await expect(page.getByText("Created 1 Jan 2027 · Never used")).toBeVisible(); // Malawi's day
  await expect(page.getByText("1,200 requests")).toBeVisible();
  expect(asked.find((a) => a.path === "/developer/keys")?.login).toBe("Bearer made-up-session");
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByText("Signed out.")).toBeVisible();
  expect(await page.evaluate(() => localStorage.getItem("chakudya:session"))).toBeNull();
});

test("a wrong password says so and keeps the email", async ({ page }) => {
  await api(page, { "POST /auth/login": { status: 401, body: { message: "Wrong email or password." } } });
  await page.goto("/account/");
  await page.getByLabel("Email").fill("me@example.org");
  await page.getByLabel("Password", { exact: true }).fill("wrong");
  await page.locator("form").getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("status")).toContainText("Wrong email or password.");
  await expect(page.getByLabel("Email")).toHaveValue("me@example.org");
});

test("create an account, then choose the password from the emailed link", async ({ page }) => {
  const asked = await api(page, { "POST /auth/signup": { body: { message: "A link is on its way." } }, "POST /auth/set-password": { body: SESSION }, "GET /developer/keys": keys() });
  await page.goto("/account/");
  await page.getByRole("button", { name: "Create account" }).click();
  await page.getByLabel("Email").fill("me@example.org");
  await page.getByRole("button", { name: "Email me a link" }).click();
  await expect(page.getByText("A link is on its way.")).toBeVisible();

  await page.goto("/account/?token=from-the-email");
  await expect(page).toHaveURL(/\/account\/$/); // the link does not stay in the address
  await page.getByLabel("New password").fill("long enough");
  await page.getByRole("button", { name: "Save and sign in" }).click();
  await expect(page.getByText("Signed in as")).toBeVisible();
  expect(asked.find((a) => a.path === "/auth/set-password")?.body).toEqual({ token: "from-the-email", password: "long enough" });
});

test("a short password is stopped before it is sent", async ({ page }) => {
  const asked = await api(page, {});
  await page.goto("/account/?token=x");
  await page.getByLabel("New password").fill("short");
  await page.getByRole("button", { name: "Save and sign in" }).click();
  await expect(page.getByLabel("New password")).toBeFocused();
  expect(asked.filter((a) => a.method === "POST")).toEqual([]);
});

test("a used link can be replaced", async ({ page }) => {
  await api(page, { "POST /auth/set-password": { status: 400, body: { message: "That link is invalid or has expired." } } });
  await page.goto("/account/?token=used");
  await page.getByLabel("New password").fill("long enough");
  await page.getByRole("button", { name: "Save and sign in" }).click();
  await expect(page.getByText("That link is invalid or has expired.")).toBeVisible();
  await page.getByRole("button", { name: "Back to sign in" }).click();
  await page.getByRole("button", { name: "Forgot your password?" }).click();
  await expect(page.getByRole("button", { name: "Send reset link" })).toBeVisible();
});

test("only the sign-in methods that are set up are shown", async ({ page }) => {
  await api(page, { "GET /auth/providers": { body: { google: true, facebook: false } } });
  await page.goto("/account/");
  await expect(page.getByRole("button", { name: "Continue with Google" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Continue with Facebook" })).toHaveCount(0);
});

test("Google sign-in finishes only in the tab that began it", async ({ page }) => {
  const asked = await api(page, { "GET /auth/providers": { body: { google: true } }, "POST /auth/exchange": { body: SESSION }, "GET /developer/keys": keys() });
  await page.goto("/account/?code=from-a-stranger");
  await expect(page.getByText("That sign-in began somewhere else.")).toBeVisible();
  expect(asked.some((a) => a.path === "/auth/exchange")).toBe(false);

  await page.route("http://api.test/auth/google/start", (r) => r.fulfill({ status: 302, headers: { Location: new URL("/account/?code=mine", page.url()).href } }));
  await page.getByRole("button", { name: "Continue with Google" }).click();
  await expect(page.getByText("Signed in as")).toBeVisible();
  expect(asked.find((a) => a.path === "/auth/exchange")?.body).toEqual({ code: "mine" });

  await page.getByRole("button", { name: "Sign out" }).click();
  await page.goto("/admin/"); // and it goes back to the page that asked
  await page.getByRole("button", { name: "Continue with Google" }).click();
  await expect(page).toHaveURL(/\/admin\/$/);
});

test("a new key is shown once, with a working example", async ({ page }) => {
  let held: unknown[] = [];
  const asked = await api(page, {
    "GET /developer/keys": () => keys(...held),
    "POST /developer/keys": () => { held = [KEY]; return { body: { key: "cnr_made_up_key" } }; },
  });
  await signedIn(page);
  await page.goto("/account/");
  await page.getByLabel("Name").fill("Clinic app");
  await page.getByRole("button", { name: "Create key" }).click();
  await expect(page.getByText("cnr_made_up_key", { exact: true })).toBeVisible();
  await expect(page.getByText("http://api.test/foods/categories")).toBeVisible();
  expect(asked.find((a) => a.method === "POST")?.body).toEqual({ label: "Clinic app" });
  await page.getByRole("button", { name: "I've saved it" }).click();
  await expect(page.getByText("cnr_made_up_key")).toHaveCount(0);
  expect(await page.evaluate(() => JSON.stringify({ ...localStorage, ...sessionStorage }))).not.toContain("cnr_made_up_key");
});

test("revoking asks first", async ({ page }) => {
  let held: unknown[] = [KEY];
  const asked = await api(page, { "GET /developer/keys": () => keys(...held), "DELETE /developer/keys/1": () => { held = []; return { body: {} }; } });
  await signedIn(page);
  await page.goto("/account/");
  await page.getByRole("button", { name: /^Revoke/ }).click();
  await page.getByRole("button", { name: "Keep it" }).click();
  expect(asked.some((a) => a.method === "DELETE")).toBe(false);
  await page.getByRole("button", { name: /^Revoke/ }).click();
  await page.getByRole("button", { name: "Revoke key" }).click();
  await expect(page.getByText("is revoked.")).toBeVisible();
  await expect(page.getByRole("article")).toHaveCount(0);
});

test("with every key in use, no form is offered", async ({ page }) => {
  await api(page, { "GET /developer/keys": keys(KEY, { ...KEY, id: 2 }, { ...KEY, id: 3 }) });
  await signedIn(page);
  await page.goto("/account/");
  await expect(page.getByText("You have all 3 keys in use.")).toBeVisible();
  await expect(page.getByLabel("Name")).toHaveCount(0);
});

test("an ended session goes back to sign in", async ({ page }) => {
  await api(page, { "GET /developer/keys": { status: 401, body: { message: "no" } } });
  await signedIn(page);
  await page.goto("/account/");
  await expect(page.getByText("Your session has ended.")).toBeVisible();
});

test("without a connection it says so and can try again", async ({ page }) => {
  await api(page, { "GET /developer/keys": keys(KEY) });
  await page.route("http://api.test/developer/keys", (r) => r.abort(), { times: 1 });
  await signedIn(page);
  await page.goto("/account/");
  await expect(page.getByText("Couldn't reach Chakudya.")).toBeVisible();
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(page.getByRole("article")).toBeVisible();
});

test("the page fits the screen and remembers the theme", async ({ page }) => {
  await api(page, { "GET /developer/keys": keys({ ...KEY, label: "x".repeat(60) }, { ...KEY, id: 2 }) });
  await signedIn(page);
  await page.goto("/account/");
  await expect(page.getByRole("article")).toHaveCount(2);
  expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
  expect((await page.getByLabel("Name").boundingBox())!.height).toBeGreaterThanOrEqual(44);
  const before = await page.locator("html").getAttribute("data-theme");
  await page.getByRole("button", { name: /^Switch to/ }).click();
  await page.reload();
  await expect(page.locator("html")).not.toHaveAttribute("data-theme", before!);
});

const ASKING: Record<string, Answer> = { "GET /developer/keys": keys({ ...KEY, id: 2, label: "Claude", connected: true }), "POST /connect/ask": { body: { data: { name: "Claude", goes_to: "claude.example" } } }, "POST /connect/answer": { body: { data: { to: "https://claude.example/back?code=c" } } } };

test("an assistant is allowed after signing in, and the address is emptied", async ({ page }) => {
  await page.route("https://claude.example/**", (r) => r.fulfill({ body: "back in the app", contentType: "text/html" }));
  const asked = await api(page, { ...ASKING, "POST /auth/login": { body: SESSION } });
  await page.goto("/account/?connect=signed.request");
  await expect(page.getByText("Sign in to connect the app.")).toBeVisible();
  expect(page.url()).not.toContain("signed");
  await page.reload(); // as when Google or Facebook sends somebody back
  await page.getByLabel("Email").fill("me@example.org");
  await page.getByLabel("Password", { exact: true }).fill("long enough");
  await page.locator("form").getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: "Allow Claude to use Chakudya?" })).toBeVisible();
  await expect(page.getByText("claude.example")).toBeVisible();
  expect(asked.some((a) => a.path === "/connect/answer")).toBe(false);
  expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
  await page.getByRole("button", { name: "Allow", exact: true }).click();
  await expect(page).toHaveURL("https://claude.example/back?code=c");
  expect(asked.find((a) => a.path === "/connect/answer")).toMatchObject({ login: "Bearer made-up-session", body: { request: "signed.request", allow: true } });
});

test("an assistant can be refused, and an old request leads to the account", async ({ page }) => {
  await page.route("https://claude.example/**", (r) => r.fulfill({ body: "back in the app", contentType: "text/html" }));
  await signedIn(page);
  const asked = await api(page, ASKING);
  await page.goto("/account/?connect=signed.request");
  await page.getByRole("button", { name: "Don't allow" }).click();
  await expect(page.getByText("back in the app")).toBeVisible();
  expect(asked.find((a) => a.path === "/connect/answer")?.body).toMatchObject({ allow: false });
  await page.unroute("http://api.test/**");
  await api(page, { ...ASKING, "POST /connect/ask": { status: 400, body: { message: "This request is too old." } } });
  await page.goto("/account/?connect=old");
  await expect(page.getByText("This request is too old.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Allow", exact: true })).toHaveCount(0);
  await page.getByRole("button", { name: "Go to my account" }).click();
  await expect(page.getByText("connected app", { exact: true })).toBeVisible();
  await expect(page.getByText("0 of 3")).toBeVisible(); // it does not count as one of their keys
  await page.getByRole("button", { name: "Remove Claude" }).click();
  await expect(page.getByText("You can connect it again from the app.")).toBeVisible();
});
