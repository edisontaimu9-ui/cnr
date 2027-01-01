import type { Page, Request } from "@playwright/test";

/** The JSON sent, or the text of a form. */
function bodyOf(request: Request): unknown {
  try { return request.postDataJSON(); } catch { return request.postData(); }
}

export interface Asked { method: string; path: string; body: unknown; login: string | undefined }
export type Answer = { status?: number; body: unknown };

/** A made-up API. Answers by "METHOD /path", and keeps what was asked. */
export async function api(page: Page, answers: Record<string, Answer | (() => Answer)>): Promise<Asked[]> {
  const asked: Asked[] = [];
  await page.route("**/config.json", (r) => r.fulfill({ json: { api: "http://api.test" } }));
  await page.route("http://api.test/**", async (route) => {
    const request = route.request();
    const headers = { "Access-Control-Allow-Origin": "*", "Access-Control-Allow-Headers": "*", "Access-Control-Allow-Methods": "*" };
    if (request.method() === "OPTIONS") return route.fulfill({ status: 204, headers });
    const path = new URL(request.url()).pathname;
    asked.push({ method: request.method(), path, body: bodyOf(request), login: request.headers().authorization });
    const found = answers[`${request.method()} ${path}`] ?? { status: 404, body: { message: "Not in this test" } };
    const answer = typeof found === "function" ? found() : found;
    return route.fulfill({ status: answer.status ?? 200, headers, json: answer.body });
  });
  return asked;
}

/** As if the person had signed in before. */
export async function signedIn(page: Page) {
  await page.addInitScript(() => localStorage.setItem("chakudya:session", JSON.stringify({ token: "made-up-session", email: "me@example.org", expiresAt: Date.now() + 1e6 })));
}

