import { ApiError, call } from "../lib/api";
import { newId, type Chat, type Message, type Source } from "./kept";

export const LONGEST = 600;
const PATIENCE = 45_000;
const SOURCES_WANTED = [6, 8, 5, 7]; // asking again searches a little differently, so it can be worded differently

interface Reply { data: { answer?: string; intent?: string; sources?: { title?: string | null; source?: string | null }[] } }

// Citation marks in any bracket the model uses: [1], [1, 2], 【1】, 【1†source】
const CITED = /\s*[[\u3010\uFF3B]\s*(\d{1,2}(?:\s*[,\u3001\uFF0C]\s*\d{1,2})*)(?:\s*\u2020[^\]\u3011\uFF3D]*)?\s*[\]\u3011\uFF3D]/g;

/** The answer without its marks, and each source it leans on, once. Small talk has none. */
export function shaped({ answer = "", intent, sources = [] }: Reply["data"]): { text: string; sources: Source[] } {
  const cited = new Set([...answer.matchAll(CITED)].flatMap((m) => m[1]!.split(/[,\u3001\uFF0C]/).map(Number)));
  const text = answer.replace(CITED, "").replace(/\s+([.,;:!?])/g, "$1").replace(/([,;])\s*([.,;:!?])/g, "$2").trim();
  const used = new Map<string, Source>();
  if (intent !== "general_chat") {
    for (const n of [...cited].sort((a, b) => a - b)) {
      const s = sources[n - 1];
      const title = s?.title || s?.source || "";
      const source = s?.source && s.source !== "knowledge_base" && s.source !== title ? s.source : "";
      const key = `${title}|${source}`.toLowerCase();
      if (title && !used.has(key)) used.set(key, { title, source });
    }
  }
  return { text: text || answer, sources: [...used.values()].slice(0, 6) };
}

// "What about 50 g?" means nothing alone, and the search would find something unrelated.
const FOLLOWS = /^(and\b|what about\b|how about\b|what of\b|ok(ay)?\b|compare\b|versus\b|vs\.?\s|also\b|same for\b|now\b|then\b|instead\b|with\b|without\b|which (one )?is\b)|^\d+(\.\d+)?\s*(g|kg|ml|l|cups?|spoons?|tbsp|tsp|pieces?|servings?|portions?)\b|\b\d+(\.\d+)?\s*(g|kg|ml|cups?|spoons?|tbsp|tsp)\b/i;
const POINTS = /\b(it|its|that|this|they|them|their|those|these|there|same|more)\b/i;

/** A short follow-up, sent together with the question it follows. */
export function inFull(question: string, before: Message[]): string {
  const words = question.split(/\s+/).length;
  if (words > 9 || !(FOLLOWS.test(question) || (words <= 7 && POINTS.test(question)))) return question;
  const last = [...before].reverse().find((m) => m.role === "user");
  return last ? `${last.apiText || last.text} ${question}`.slice(0, LONGEST * 2) : question;
}

/** The last turns, so the server can tell what "it" is. Answers still come only from sources. */
const history = (before: Message[]) => before.filter((m) => !m.error && m.text.trim()).slice(-4)
  .map((m) => ({ role: m.role === "user" ? "user" : "assistant", text: m.text.replace(/\s+/g, " ").trim().slice(0, 300) }));

// A dose of insulin is never shown to somebody who did not ask about diabetes.
const DOSE = /units? of (?:rapid|short|long)?[- ]?(?:acting )?insulin|insulin dos(?:e|ing)|units of insulin/i;
const DIABETES = /insulin|diabet|glucose|glycaem|glycem|carbohydrate counting|carb counting/i;

const WHY: Record<number, string> = { 0: "Couldn't reach NutriMind. Check your connection and try again.", 400: "I couldn't read that question. Try rephrasing it.", 429: "NutriMind is very busy right now. Please wait a minute and try again." };

/** Asks, and always answers with a message to show. */
export async function answerTo(chat: Chat, before: Message[], question: Message, who: string, attempt = 0): Promise<Message> {
  const query = question.apiText ?? question.text;
  const turns = history(before);
  const body = { query, context: chat.mode, ...(turns.length && { history: turns }), ...(attempt && { top_k: SOURCES_WANTED[attempt % SOURCES_WANTED.length] }) };
  const ask = (more: object) => call<Reply>("POST", "/p/rag/ask", { body: { ...body, ...more }, wait: PATIENCE });
  try {
    const { data } = await ask(who ? { session_id: who } : {}).catch((error: unknown) => {
      if (who && error instanceof ApiError && error.status && error.status !== 429) return ask({}); // answer without its notes
      throw error;
    });
    if (!data?.answer?.trim()) throw new ApiError("", 500);
    if (DOSE.test(data.answer) && !DIABETES.test(query)) return { role: "bot", text: "I wasn't sure what you meant, so I haven't answered. Try again with the food name, for example \u201CHow many calories are in 50 g of nsima?\u201D", sources: [] };
    return { role: "bot", ...shaped(data), tries: attempt, fid: newId() };
  } catch (error) {
    const status = error instanceof ApiError ? error.status : 500;
    return { role: "bot", error: true, text: WHY[status] ?? "NutriMind had a problem answering. Please try again.", retry: question.text };
  }
}

/** A short note of the question, kept by the server for this browser's random id. */
export const noteDown = (who: string, question: string) => { if (who) void call("POST", "/p/memory/write", { body: { session_id: who, content: `User asked: ${question}`.slice(0, 300) } }).catch(() => undefined); };

export async function rate(m: Message, question: string, mode: string): Promise<boolean> {
  try {
    await call("POST", "/p/feedback", { body: { fid: m.fid, rating: m.fb ?? "none", reason: m.fbReason ?? "", mode, question, answer: m.text } });
    return true;
  } catch { return false; }
}
