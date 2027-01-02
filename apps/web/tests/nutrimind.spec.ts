import { expect, test, type Page } from "@playwright/test";
import { api, type Answer } from "./api";

const ANSWER = "**Nsima** is mostly energy [1].\n\n- Energy: 110 kcal\n- Protein: 2.5 g\n- Iron: 0.4 mg per 100 g\n\nTip: eat it with *beans* [1, 2]. <img src=x onerror=alert(1)>";
const SOURCES = [{ id: 1, source: "foods", title: "Made-up nsima" }, { id: 2, source: "knowledge_base", title: "Made-up guide" }, { id: 3, source: "foods", title: "Never cited" }];
const said = (answer: string, more = {}): Answer => ({ body: { status: "success", data: { answer, intent: "food_nutrients", sources: SOURCES, ...more } } });
const BASE: Record<string, Answer | (() => Answer)> = { "POST /p/rag/ask": said(ANSWER), "POST /p/memory/write": { body: {} }, "POST /p/feedback": { status: 201, body: {} } };

async function open(page: Page, more: typeof BASE = {}) {
  await page.emulateMedia({ reducedMotion: "reduce" }); // answers come whole
  const asked = await api(page, { ...BASE, ...more });
  await page.goto("/nutrimind/");
  return { to: (path: string) => asked.filter((a) => a.path === path).map((a) => a.body as Record<string, unknown>), asked };
}
async function ask(page: Page, question: string) {
  await page.getByRole("textbox", { name: "Your question", exact: true }).fill(question);
  await page.getByRole("button", { name: "Send", exact: true }).click();
  await expect(page.getByRole("log")).toHaveAttribute("aria-busy", "false");
}
const kept = (page: Page) => page.evaluate(() => JSON.parse(localStorage.getItem("cnr.nutrimind.v2") ?? "null"));

test("an answer is shown with the sources it used, and is only ever text", async ({ page }) => {
  const { to, asked } = await open(page);
  await ask(page, "How much energy is in nsima?");
  const log = page.getByRole("log");
  await expect(log.locator("strong", { hasText: "Nsima" })).toBeVisible();
  await expect(log.getByText("110 kcal")).toBeVisible();
  await expect(log.getByText("<img src=x onerror=alert(1)>")).toBeVisible();
  await expect(log.locator('img[src="x"]')).toHaveCount(0);
  await expect(log.getByText("[1]")).toHaveCount(0);
  await log.getByText("Sources (2)").click();
  await expect(log.getByText("Made-up nsima · foods")).toBeVisible();
  await expect(log.getByText("Never cited")).toHaveCount(0);
  const [body] = to("/p/rag/ask");
  expect(body).toEqual({ query: "How much energy is in nsima?", context: "both", session_id: expect.stringMatching(/^nm_[a-z0-9]{16}$/) });
  expect(to("/p/memory/write")).toEqual([{ session_id: body!.session_id, content: "User asked: How much energy is in nsima?" }]);
  expect(asked.every((a) => a.login === undefined)).toBe(true); // nobody needs a key
});

test("a follow-up goes with what it follows", async ({ page }) => {
  const { to } = await open(page);
  await ask(page, "How much energy is in nsima?");
  await ask(page, "What about 50 g?");
  expect(to("/p/rag/ask")[1]).toMatchObject({ query: "How much energy is in nsima? What about 50 g?", history: [{ role: "user", text: "How much energy is in nsima?" }, { role: "assistant" }] });
  await expect(page.getByText("What about 50 g?", { exact: true })).toBeVisible();
});

test("small talk has no sources, and an unasked insulin dose is not shown", async ({ page }) => {
  let n = 0;
  await open(page, { "POST /p/rag/ask": () => (n++ ? said("Take 4 units of insulin.") : said("Hello [1]!", { intent: "general_chat" })) });
  await ask(page, "Hi");
  await expect(page.getByText("Hello!", { exact: true })).toBeVisible();
  await expect(page.getByText(/^Sources/)).toHaveCount(0);
  await ask(page, "How much nsima should I eat?");
  await expect(page.getByText("I wasn't sure what you meant")).toBeVisible();
  await expect(page.getByText("units of insulin")).toHaveCount(0);
});

test("if its notes are the trouble, it answers without them", async ({ page }) => {
  let n = 0;
  const { to } = await open(page, { "POST /p/rag/ask": () => (n++ ? said("Yes.") : { status: 502, body: {} }) });
  await ask(page, "Is maize a cereal?");
  await expect(page.getByText("Yes.", { exact: true })).toBeVisible();
  expect(to("/p/rag/ask").map((b) => "session_id" in b)).toEqual([true, false]);
});

test("when it is busy it says so, and the question can be tried again", async ({ page }) => {
  let n = 0;
  await open(page, { "POST /p/rag/ask": () => (n++ ? said("Yes.") : { status: 429, body: {} }) });
  await ask(page, "Is maize a cereal?");
  await expect(page.getByRole("alert")).toContainText("very busy");
  expect((await kept(page)).chats[0].messages).toHaveLength(1);
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(page.getByText("Yes.", { exact: true })).toBeVisible();
  await expect(page.getByText("Is maize a cereal?", { exact: true })).toHaveCount(1);
});

test("retry asks the same thing and searches differently", async ({ page }) => {
  const { to } = await open(page);
  await ask(page, "Is maize a cereal?");
  await page.getByRole("button", { name: "Retry" }).click();
  await expect.poll(() => to("/p/rag/ask").length).toBe(2);
  expect(to("/p/rag/ask")[1]).toMatchObject({ query: "Is maize a cereal?", top_k: 8 });
  await expect(page.getByText("Is maize a cereal?", { exact: true })).toHaveCount(1);
  expect(to("/p/memory/write")).toHaveLength(1);
});

test("an edited question replaces what came after it, or starts a branch", async ({ page }) => {
  await open(page);
  await ask(page, "First question?");
  await ask(page, "Second question here?");
  await page.getByRole("button", { name: "Edit" }).last().click();
  await page.getByLabel("Your question, changed").fill("Third question here?");
  await page.getByRole("button", { name: "Send as new branch" }).click();
  await expect(page.getByText("Branched from “First question?”")).toBeVisible();
  await expect(page.getByText("Third question here?", { exact: true })).toBeVisible();
  await expect(page.getByRole("log")).toHaveAttribute("aria-busy", "false");
  const { chats } = await kept(page);
  expect(chats.map((c: { messages: { text: string }[] }) => c.messages.filter((_, i) => i % 2 === 0).map((m) => m.text))).toEqual([["First question?", "Third question here?"], ["First question?", "Second question here?"]]);
  await page.getByRole("button", { name: "Edit" }).first().click();
  await page.getByLabel("Your question, changed").fill("Fourth question here?");
  await page.getByRole("button", { name: "Save and send" }).click();
  await expect(page.getByText("Third question here?", { exact: true })).toHaveCount(0);
});

test("an answer is rated, with a reason, and the rating can be taken back", async ({ page }) => {
  const { to } = await open(page);
  await ask(page, "Is maize a cereal?");
  await page.getByRole("button", { name: "Bad answer" }).click();
  await page.getByRole("button", { name: "Unclear" }).click();
  await expect(page.getByRole("button", { name: "Unclear" })).toHaveAttribute("aria-pressed", "true");
  await page.getByRole("button", { name: "Bad answer" }).click();
  await expect(page.getByText("Feedback removed")).toBeVisible();
  const sent = to("/p/feedback");
  expect(sent.map((f) => [f.rating, f.reason])).toEqual([["down", ""], ["down", "unclear"], ["none", ""]]);
  expect(new Set(sent.map((f) => f.fid)).size).toBe(1);
  expect(sent[0]).toMatchObject({ fid: expect.stringMatching(/^[a-z0-9]{8,40}$/), mode: "both", question: "Is maize a cereal?" });
});

test("chats are kept, opened again and deleted, and interests forgotten", async ({ page }) => {
  await open(page);
  await ask(page, "Which foods have iron?");
  await page.getByRole("button", { name: "New chat" }).click();
  await ask(page, "How much protein is in an egg?");
  await page.reload();
  await expect(page.getByText("How much protein is in an egg?", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Chats and memory" }).click();
  await expect(page.getByText(/You have been exploring: .*protein.*iron/)).toBeVisible();
  const before = await page.evaluate(() => localStorage.getItem("cnr.nutrimind.sid"));
  await page.getByRole("button", { name: "Forget my interests" }).click();
  await expect(page.getByText("Nothing yet.")).toBeVisible();
  await page.getByRole("button", { name: "Delete How much protein" }).click();
  await page.getByRole("button", { name: "Delete", exact: true }).click();
  await expect(page.getByRole("button", { name: /How much protein/ })).toHaveCount(0);
  await page.getByLabel("Let it use my past questions").uncheck();
  await page.getByRole("button", { name: /^Which foods have iron/ }).click();
  await expect(page.getByText("Which foods have iron?", { exact: true })).toBeVisible();
  expect(before).toMatch(/^nm_/);
  expect(await page.evaluate(() => localStorage.getItem("cnr.nutrimind.sid"))).toBeNull();
});

test("with its notes switched off, nothing is noted down", async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("cnr.nutrimind.v2", JSON.stringify({ v: 2, chats: [{ id: "a", messages: "broken" }], server: false })));
  const { to } = await open(page);
  await ask(page, "Is maize a cereal?");
  expect(to("/p/rag/ask")).toEqual([{ query: "Is maize a cereal?", context: "both" }]);
  expect(to("/p/memory/write")).toEqual([]);
});

test("a barcode is read from a photo on its side, and the photo stays here", async ({ page }) => {
  const { to, asked } = await open(page);
  await page.locator('input[data-from="gallery"]').setInputFiles("tests/nutrimind/barcode.png");
  await expect.poll(() => to("/p/rag/ask").length, { timeout: 15_000 }).toBe(1);
  expect(to("/p/rag/ask")[0]!.query).toBe("What are the nutrition facts for the packaged product with barcode 5901234123457?");
  expect(asked.every((a) => JSON.stringify(a.body).length < 500)).toBe(true);
});

test("a photo with no barcode says so, and a typed number is looked up", async ({ page }) => {
  const { to } = await open(page);
  await page.locator('input[data-from="gallery"]').setInputFiles("public/images/nutrimind-mark-96.png");
  await expect(page.getByText("Couldn't read a barcode.")).toBeVisible({ timeout: 15_000 });
  await ask(page, "5901234123457");
  await ask(page, "5901234123458"); // its check digit is wrong, so it is only a number
  expect(to("/p/rag/ask").map((b) => b.query)).toEqual(["What are the nutrition facts for the packaged product with barcode 5901234123457?", "5901234123458"]);
});

test("the welcome offers four questions that fit the mode", async ({ page }) => {
  const { to } = await open(page);
  await page.getByRole("button", { name: "Clinical" }).click();
  await expect(page.getByText("Ask about clinical nutrition")).toBeVisible();
  const ideas = page.locator(".nm-ideas button");
  await expect(ideas).toHaveCount(4);
  await ideas.first().click();
  await expect.poll(() => to("/p/rag/ask")[0]?.context).toBe("clinical");
});

test("an answer appears bit by bit, and can be shown whole at once", async ({ page }) => {
  await api(page, { ...BASE, "POST /p/rag/ask": said("word ".repeat(900) + "**end**") });
  await page.goto("/nutrimind/");
  await page.getByRole("textbox", { name: "Your question" }).fill("Is maize a cereal?");
  await page.getByRole("button", { name: "Send", exact: true }).click();
  await page.getByRole("button", { name: "Show the whole answer now" }).click();
  await expect(page.locator("strong", { hasText: "end" })).toBeVisible({ timeout: 500 });
});

test("it fits the screen, empty, full and with the drawer open", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await open(page);
  const over = () => page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
  expect(await over()).toBeLessThanOrEqual(0);
  await ask(page, "x".repeat(300));
  expect(await over()).toBeLessThanOrEqual(0);
  await expect(page.getByRole("textbox", { name: "Your question" })).toBeInViewport();
  await page.getByRole("button", { name: "Chats and memory" }).click();
  expect(await over()).toBeLessThanOrEqual(0);
  expect(errors).toEqual([]);
});
