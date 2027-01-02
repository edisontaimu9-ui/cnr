import { lasting } from "../lib/store";
import { IDEAS, TOPICS, type Idea, type Mode, type Time } from "./topics";

/** Chats and interests, kept in this browser only, under the names the old page used. */
const KEPT = "cnr.nutrimind.v2";
const WHO = "cnr.nutrimind.sid";
const MESSAGES = 40, CHATS = 25, RECENT = 12;

export interface Source { title: string; source: string }
export interface Message {
  role: "user" | "bot"; text: string;
  apiText?: string; // what was really asked, when the question followed another
  sources?: Source[]; tries?: number; fid?: string; fb?: "up" | "down"; fbReason?: string;
  error?: boolean; retry?: string;
}
export interface Chat { id: string; title: string; messages: Message[]; mode: Mode; updated: number; branchOf: string }
export interface Memory { topics: Record<string, number>; recent: string[]; shown: string[]; visits: number; seen: number; last: unknown }
export interface Kept { activeId: string; chats: Chat[]; memory: Memory; server: boolean }

const letters = (n: number) => Array.from(crypto.getRandomValues(new Uint8Array(n)), (b) => (b % 36).toString(36)).join("");
export const newId = () => letters(12);
export const newChat = (more: Partial<Chat> = {}): Chat => ({ id: newId(), title: "", messages: [], mode: "both", updated: Date.now(), branchOf: "", ...more });
export const activeOf = (k: Kept) => k.chats.find((c) => c.id === k.activeId)!;
export const newest = (chats: Chat[]) => [...chats].sort((a, b) => b.updated - a.updated);

type Loose = Record<string, unknown>;
const isObject = (v: unknown): v is Loose => typeof v === "object" && v !== null;
const strings = (v: unknown, most: number) => (Array.isArray(v) ? v.filter((x): x is string => typeof x === "string").slice(0, most) : []);
const short = (v: unknown) => (typeof v === "string" ? v.slice(0, 80) : "");

function chatOf(c: Loose): Chat {
  const messages = (c.messages as unknown[]).filter((m): m is Message => isObject(m) && typeof m.text === "string" && (m.role === "user" || m.role === "bot"));
  return { id: String(c.id), title: short(c.title), messages: messages.slice(-MESSAGES), mode: c.mode === "general" || c.mode === "clinical" ? c.mode : "both", updated: Number(c.updated) || Date.now(), branchOf: short(c.branchOf) };
}

function memoryOf(m: unknown): Memory {
  const of = isObject(m) ? m : {};
  const counts = isObject(of.topics) ? of.topics : {};
  return {
    topics: Object.fromEntries(Object.keys(TOPICS).flatMap((t) => (Number(counts[t]) > 0 ? [[t, Math.min(999, Number(counts[t]))]] : []))),
    recent: strings(of.recent, RECENT), shown: strings(of.shown, 8), visits: Number(of.visits) || 0, seen: Number(of.seen) || 0, last: of.last ?? null,
  };
}

/** What was kept, whatever state it is in. There is always one open chat. */
export function load(): Kept {
  let found: unknown = null;
  try { found = JSON.parse(lasting.get(KEPT) ?? "null"); } catch { /* start fresh */ }
  const of = isObject(found) ? found : {};
  const chats = (Array.isArray(of.chats) ? of.chats : []).filter((c): c is Loose => isObject(c) && typeof c.id === "string" && Array.isArray(c.messages)).map(chatOf);
  const open = chats.find((c) => c.id === of.activeId) ?? newest(chats)[0] ?? newChat();
  return { activeId: open.id, chats: chats.length ? chats : [open], memory: { ...memoryOf(of.memory), seen: Date.now() }, server: of.server !== false };
}

/** Keeps the newest chats. Errors, and empty chats that are not open, are not worth keeping. */
export function save(k: Kept): void {
  let chats = k.chats.filter((c) => c.id === k.activeId || c.messages.length)
    .sort((a, b) => Number(b.id === k.activeId) - Number(a.id === k.activeId) || b.updated - a.updated).slice(0, CHATS)
    .map((c) => ({ ...c, messages: c.messages.filter((m) => !m.error).slice(-MESSAGES) }));
  for (;;) { // when the browser is full, the oldest chat goes
    const text = JSON.stringify({ v: 2, ...k, chats });
    lasting.set(KEPT, text);
    if (lasting.get(KEPT) === text || chats.length < 2) return;
    chats = chats.slice(0, -1);
  }
}

/** A random id for this browser, so that the server's notes have no name on them. */
export function visitor(): string {
  let id = lasting.get(WHO) ?? "";
  if (!/^nm_[a-z0-9]{12,40}$/.test(id)) {
    id = `nm_${letters(16)}`;
    lasting.set(WHO, id);
  }
  return lasting.get(WHO) === id ? id : "";
}

// ── what you keep asking about ──────────────────────────────

export function noticed(m: Memory, question: string): Memory {
  const topics = { ...m.topics };
  for (const [t, [, , about]] of Object.entries(TOPICS)) if (about.test(question)) topics[t] = (topics[t] ?? 0) + 1;
  return { ...m, topics, recent: [question, ...m.recent.filter((x) => x.toLowerCase() !== question.toLowerCase())].slice(0, RECENT), last: { q: question.slice(0, 160), topics: [], at: Date.now() } };
}

export function forgotten(k: Kept): Kept {
  lasting.set(WHO, null); // the server's notes can no longer be reached from this browser
  return { ...k, memory: memoryOf(null) };
}

export const interests = (m: Memory, n: number) => Object.entries(m.topics).sort((a, b) => b[1] - a[1]).slice(0, n).map(([t]) => t);

// ── the welcome ─────────────────────────────────────────────

const timeOf = (hour: number): Time => (hour < 10 ? "morning" : hour < 15 ? "midday" : hour < 21 ? "evening" : "night");

/** Four questions that suit the time of day and the person, and differ from last time. */
function ideas(m: Memory, mode: Mode, time: Time): Idea[] {
  const top = interests(m, 3);
  const asked = new Set(m.recent.map((x) => x.toLowerCase()));
  const scored = IDEAS.filter(([, , of, , when]) => (mode === "both" || of === mode) && (!when || when === time))
    .map((idea) => {
      const [, question, , topic, when] = idea;
      const liked = top[0] === topic ? 2.5 : top.includes(topic) ? 1.5 : 0;
      return { idea, score: Math.random() * 2 + liked + (when ? 1.5 : 0) - (m.shown.includes(question) ? 1.5 : 0) - (asked.has(question.toLowerCase()) ? 4 : 0) };
    }).sort((a, b) => b.score - a.score).map((s) => s.idea);
  const picked: Idea[] = [];
  for (const idea of scored) if (picked.length < 4 && !picked.some((p) => p[3] === idea[3])) picked.push(idea);
  const other = mode === "both" && new Set(picked.map((p) => p[2])).size === 1 && scored.find((i) => i[2] !== picked[0]![2] && !picked.some((p) => p[3] === i[3]));
  return other ? [...picked.slice(0, 3), other] : picked;
}

const MEALS: Record<Time, string> = { morning: "Planning breakfast or the day's meals? ", midday: "Thinking about lunch? ", evening: "Planning dinner? ", night: "" };

export interface Welcome { title: string; says: string; ideas: Idea[] }
export function welcome(m: Memory, mode: Mode): Welcome {
  const hour = new Date().getHours();
  const hello = hour < 5 ? "Hello" : hour < 12 ? "Good morning" : hour < 17 ? "Good afternoon" : "Good evening";
  const top = interests(m, 2).map((t) => TOPICS[t]![0]);
  const says = mode === "clinical" ? "Ask about clinical nutrition: renal and diabetic diets, tube feeding, screening and more. Answers come with their sources."
    : m.recent.length && top.length ? `Last time you were exploring ${top.join(" and ")}. Pick up where you left off, or ask something new.`
      : `${MEALS[timeOf(hour)]}Ask about Malawian foods, nutrients and nutrition guidance. Answers come with their sources.`;
  return { title: m.recent.length ? `${hello}! Welcome back` : `${hello}, I'm NutriMind`, says, ideas: ideas(m, mode, timeOf(hour)) };
}
