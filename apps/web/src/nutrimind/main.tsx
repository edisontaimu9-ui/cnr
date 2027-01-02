import { render } from "preact";
import { useEffect, useMemo, useRef, useState } from "preact/hooks";
import { startApp } from "../app/install";
import { Layout } from "../ui/layout";
import { answerTo, inFull, LONGEST, noteDown, rate } from "./ask";
import { aboutBarcode, barcodeIn, isBarcode } from "../lib/barcode";
import { Drawer } from "./drawer";
import { Branch, History, Photos, Scan, Send, Stop } from "./icons";
import { activeOf, forgotten, load, newChat, newest, noticed, save, visitor, welcome, type Chat, type Kept, type Message } from "./kept";
import { Answer, fit, Question, sends, Thinking } from "./message";
import type { Mode } from "./topics";
import "../styles/main.css";
import "../styles/nutrimind.css";

const MODES: [Mode, string][] = [["both", "✨ All"], ["general", "🍲 Everyday"], ["clinical", "🩺 Clinical"]];
const NO_CODE = "Couldn't read a barcode. Use a sharp photo with the whole barcode in it, or type the number under it.";

function Composer({ busy, revealing, onAsk, onSkip }: { busy: boolean; revealing: boolean; onAsk: (q: string) => void; onSkip: () => void }) {
  const [text, setText] = useState("");
  const [says, setSays] = useState("");
  const [reading, setReading] = useState(false);
  const box = useRef<HTMLTextAreaElement>(null), camera = useRef<HTMLInputElement>(null), gallery = useRef<HTMLInputElement>(null);
  useEffect(() => fit(box.current), [text]);
  function send() { if (text.trim() && !busy) { onAsk(text); setText(""); setSays(""); } }
  async function scan(input: HTMLInputElement) {
    const photos = [...(input.files ?? [])].slice(0, 6);
    input.value = "";
    if (!photos.length) return;
    setReading(true);
    setSays("Reading the barcode…");
    const code = await barcodeIn(photos).catch(() => undefined);
    setReading(false);
    setSays(code ? "" : code === null ? NO_CODE : "The barcode reader couldn't be loaded. Type the number instead.");
    if (code) onAsk(aboutBarcode(code));
  }
  return (
    <>
      <form class="nm-box" aria-label="Ask NutriMind" onSubmit={(e) => { e.preventDefault(); if (revealing) onSkip(); else send(); }}>
        <textarea ref={box} rows={1} maxLength={LONGEST} placeholder="Ask about a food" aria-label="Your question" value={text} onInput={(e) => setText(e.currentTarget.value)} onKeyDown={(e) => { if (sends(e)) { e.preventDefault(); send(); } }} />
        <input ref={camera} type="file" accept="image/*" capture="environment" hidden data-from="camera" onChange={(e) => void scan(e.currentTarget)} />
        <input ref={gallery} type="file" accept="image/*" multiple hidden data-from="gallery" onChange={(e) => void scan(e.currentTarget)} />
        <button type="button" disabled={busy || reading} aria-label="Scan a barcode" title="Scan a barcode" onClick={() => camera.current?.click()}><Scan /></button>
        <button type="button" disabled={busy || reading} aria-label="Choose photos of a barcode" title="Choose photos of a barcode" onClick={() => gallery.current?.click()}><Photos /></button>
        <button type="submit" class="nm-send" disabled={busy && !revealing} aria-label={revealing ? "Show the whole answer now" : "Send"}>{revealing ? <Stop /> : <Send />}</button>
      </form>
      <p class="quiet" role="status">{says}</p>
    </>
  );
}

function NutriMind() {
  const now = useRef<Kept>(null!);
  now.current ??= load();
  const [, draw] = useState(0);
  const [waiting, setWaiting] = useState(false);
  const [revealing, setRevealing] = useState<Message | null>(null);
  const [drawer, setDrawer] = useState(false);
  const [toast, setToast] = useState("");
  const [fresh, setFresh] = useState(0);
  const end = useRef<HTMLDivElement>(null);
  const k = now.current, chat = activeOf(k);
  const busy = waiting || revealing !== null;
  const change = (next: Partial<Kept>) => { now.current = { ...now.current, ...next }; save(now.current); draw((n) => n + 1); };
  const alter = (id: string, how: (c: Chat) => Partial<Chat>) => change({ chats: now.current.chats.map((c) => (c.id === id ? { ...c, ...how(c) } : c)) });
  const open = (c: Chat) => { change({ activeId: c.id, chats: now.current.chats.some((x) => x.id === c.id) ? now.current.chats : [c, ...now.current.chats] }); setDrawer(false); };

  // Chosen once for each welcome, or the questions would change under the finger
  const hello = useMemo(() => welcome(now.current.memory, chat.mode), [chat.id, chat.mode, fresh, chat.messages.length === 0]);
  useEffect(() => { if (!chat.messages.length) change({ memory: { ...now.current.memory, shown: hello.ideas.map((i) => i[1]) } }); }, [hello]);
  useEffect(() => { if (chat.messages.length) end.current?.scrollIntoView({ block: "end" }); }, [chat.id, chat.messages.length, waiting]);
  useEffect(() => { if (!toast) return; const timer = setTimeout(() => setToast(""), 2500); return () => clearTimeout(timer); }, [toast]);

  /** Asks in a chat, after the messages in `before`. */
  async function ask(asked: string, to = chat, before = to.messages, attempt = 0) {
    const typed = asked.trim().slice(0, LONGEST);
    if (!typed || busy) return;
    const text = isBarcode(typed) ? aboutBarcode(typed) : typed;
    before = before.filter((m) => !m.error);
    const question: Message = { role: "user", text, apiText: inFull(text, before) };
    setWaiting(true);
    if (!attempt) change({ memory: noticed(now.current.memory, text) });
    alter(to.id, (c) => ({ messages: [...before, question], title: c.title || text.slice(0, 60), updated: Date.now() }));
    const who = now.current.server ? visitor() : "";
    const reply = await answerTo(to, before, question, who, attempt);
    alter(to.id, () => ({ messages: [...before, question, reply], updated: Date.now() }));
    setWaiting(false);
    if (reply.error) return;
    if (!attempt) noteDown(who, text);
    if (!matchMedia("(prefers-reduced-motion: reduce)").matches) setRevealing(reply);
  }

  /** A new chat with a copy of this one's messages up to `end`. This one stays as it is. */
  function branch(upTo: number): Chat {
    const title = chat.title || "Chat";
    const made = newChat({ title, branchOf: title, mode: chat.mode, messages: chat.messages.slice(0, upTo).filter((m) => !m.error) });
    open(made);
    return made;
  }
  async function judge(m: Message, i: number, fb?: "up" | "down", fbReason?: string) {
    const rated = { ...m, fb, fbReason };
    alter(chat.id, (c) => ({ messages: c.messages.map((x) => (x === m ? rated : x)) }));
    const sent = await rate(rated, chat.messages[i - 1]?.text ?? "", chat.mode);
    setToast(!sent ? "Couldn't send it. It is kept on this device." : fb ? "Thanks for the feedback" : "Feedback removed");
  }
  function remove(id: string) {
    const left = now.current.chats.filter((c) => c.id !== id);
    if (!left.length) left.push(newChat());
    change({ chats: left, activeId: id === now.current.activeId ? newest(left)[0]!.id : now.current.activeId });
  }

  return (
    <div class="nm">
      <div class="nm-head">
        <h1>NutriMind</h1>
        <button type="button" class="btn btn--sm" disabled={busy} aria-label="Chats and memory" onClick={() => setDrawer(true)}><History /></button>
        <button type="button" class="btn btn--sm" disabled={busy || !chat.messages.length} onClick={() => open(newChat({ mode: chat.mode }))}>New chat</button>
      </div>
      <div class="nm-thread" role="log" aria-label="Chat" aria-busy={busy}>
        {!chat.messages.length ? (
          <div class="nm-hello">
            <img src="/images/nutrimind-logo-420.webp" width="112" height="112" alt="" />
            <h2>{hello.title}</h2>
            <p class="lead">{hello.says}</p>
            <div class="nm-ideas">{hello.ideas.map(([icon, question]) => <button key={question} type="button" disabled={busy} onClick={() => void ask(question)}><span aria-hidden="true">{icon}</span>{question}</button>)}</div>
            <button type="button" class="nm-act" onClick={() => setFresh(fresh + 1)}>↻ New ideas</button>
          </div>
        ) : chat.branchOf && <p class="nm-branched"><Branch />Branched from “{chat.branchOf}”, which is unchanged.</p>}
        {chat.messages.map((m, i) => (m.role === "user"
          ? <Question key={`${chat.id} ${i} ${m.text}`} of={m} busy={busy} onSend={(text, apart) => { if (apart) { const made = branch(i); void ask(text, made); } else void ask(text, chat, chat.messages.slice(0, i)); }} />
          : <Answer key={m.fid ?? i} of={m} last={i === chat.messages.length - 1} busy={busy} revealing={revealing?.fid !== undefined && revealing.fid === m.fid} onShown={() => setRevealing(null)}
            onRetry={() => void ask(m.retry ?? chat.messages[i - 1]?.text ?? "", chat, chat.messages.slice(0, i - 1), m.error ? 0 : (m.tries ?? 0) + 1)}
            onBranch={() => { branch(i + 1); }} onRate={(fb, why) => void judge(m, i, fb, why)} />))}
        {waiting && <Thinking />}
        <div ref={end} class="nm-end" />
      </div>
      <div class="nm-composer">
        <div class="chips" role="group" aria-label="What to look in">{MODES.map(([id, name]) => <button key={id} type="button" aria-pressed={id === chat.mode} onClick={() => alter(chat.id, () => ({ mode: id }))}>{name}</button>)}</div>
        <Composer busy={busy} revealing={revealing !== null} onAsk={(q) => void ask(q)} onSkip={() => setRevealing(null)} />
        <p class="nm-fine">NutriMind uses AI and can be wrong. It gives general information and does not replace a health professional. Don't share personal or patient details. <a href="/legal/disclaimer/">Clinical disclaimer</a></p>
      </div>
      {toast && <p class="nm-toast" role="status">{toast}</p>}
      {drawer && <Drawer of={k} onClose={() => setDrawer(false)} onOpen={(id) => { change({ activeId: id }); setDrawer(false); }} onNew={() => open(newChat())} onDelete={remove} onForget={() => { change(forgotten(now.current)); setFresh(fresh + 1); }} onServer={(server) => change({ server })} />}
    </div>
  );
}

startApp();
render(<Layout><NutriMind /></Layout>, document.getElementById("app")!);
