import { useEffect, useRef, useState } from "preact/hooks";
import { call } from "../lib/api";
import { clock } from "../lib/show";
import { lasting } from "../lib/store";
import { CopyButton } from "../ui/layout";
import type { Sample } from "./samples";

// ── search ──────────────────────────────────────────────────

/** [address, title, kind, more words to find it by] */
export type Listed = [path: string, title: string, kind: string, words: string];
let list: Promise<Listed[]> | null = null;
const loaded = () => (list ??= fetch("/search.json").then((r) => r.json() as Promise<Listed[]>).catch(() => { list = null; return []; }));

/** The pages that have every word, those with it in their title first. */
export function found(all: Listed[], typed: string): Listed[] {
  const words = typed.toLowerCase().split(/\s+/).filter(Boolean);
  return all.map((page) => ({ page, title: `${page[1]} ${page[2]}`.toLowerCase(), text: page.join(" ").toLowerCase() })).filter((p) => words.every((w) => p.text.includes(w)))
    .map((p) => ({ page: p.page, score: words.filter((w) => p.title.includes(w)).length })).sort((a, b) => b.score - a.score).slice(0, 12).map((p) => p.page);
}

export function Find() {
  const [typed, setTyped] = useState("");
  const [all, setAll] = useState<Listed[]>([]);
  const box = useRef<HTMLInputElement>(null);
  useEffect(() => {
    const slash = (e: KeyboardEvent) => { if (e.key === "/" && !/^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement?.tagName ?? "")) { e.preventDefault(); box.current?.focus(); } };
    addEventListener("keydown", slash);
    return () => removeEventListener("keydown", slash);
  }, []);
  const hits = typed.trim() ? found(all, typed) : [];
  return (
    <form class="find" role="search" onSubmit={(e) => { e.preventDefault(); if (hits[0]) location.href = hits[0][0]; }}>
      <input ref={box} type="search" aria-label="Search the documentation" placeholder="Search guides and routes" value={typed} onFocus={() => void loaded().then(setAll)} onInput={(e) => { setTyped(e.currentTarget.value); if (!all.length) void loaded().then(setAll); }} onKeyDown={(e) => { if (e.key === "Escape") setTyped(""); }} />
      <div aria-live="polite">{typed.trim() && (hits.length ? <ul>{hits.map(([path, title, kind]) => <li key={path}><a href={path}><b>{title}</b><small>{kind}</small></a></li>)}</ul> : all.length > 0 && <p class="quiet">Nothing has all of these words.</p>)}</div>
    </form>
  );
}

// ── code in three languages ─────────────────────────────────

const LANGUAGE = "chakudya:language", CHANGED = "chakudya-language";

export function Samples({ samples }: { samples: Sample[] }) {
  const [language, setLanguage] = useState(lasting.get(LANGUAGE) ?? "");
  useEffect(() => {
    const change = () => setLanguage(lasting.get(LANGUAGE) ?? "");
    addEventListener(CHANGED, change);
    return () => removeEventListener(CHANGED, change);
  }, []);
  const [name, code] = samples.find((s) => s[0] === language) ?? samples[0]!;
  return (
    <div class="samples">
      <div class="samples__head">
        <div class="tabs" role="group" aria-label="Language">{samples.map(([l]) => <button key={l} type="button" aria-pressed={l === name} onClick={() => { lasting.set(LANGUAGE, l); setLanguage(l); dispatchEvent(new Event(CHANGED)); }}>{l}</button>)}</div>
        <CopyButton text={code} label="Copy" />
      </div>
      <pre class="code" tabIndex={0}>{code}</pre>
    </div>
  );
}

// ── is it working ───────────────────────────────────────────

interface Health { status: string }

export function Status() {
  const [health, setHealth] = useState<Health | null>(null);
  const [at, setAt] = useState<Date | null>(null);
  useEffect(() => {
    const look = () => { if (!document.hidden) void call<Health>("GET", "/health", { accept: 503 }).then(setHealth, () => setHealth({ status: "unreachable" })).then(() => setAt(new Date())); };
    look();
    const timer = setInterval(look, 60_000);
    return () => clearInterval(timer);
  }, []);
  if (!health || !at) return <p class="quiet" role="status">Checking…</p>;
  const well = health.status === "healthy";
  return (
    <div class="card" role="status">
      <p><i class={`dot ${well ? "dot--ok" : "dot--bad"}`} /> <strong>{well ? "Everything needed is working" : health.status === "unreachable" ? "The API can't be reached from here" : "Something the API needs is not working"}</strong></p>
      <p class="quiet">Checked at {clock(at)}, Malawi time.</p>
    </div>
  );
}
