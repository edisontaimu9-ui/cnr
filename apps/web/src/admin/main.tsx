import { render, type FunctionComponent } from "preact";
import { useCallback, useEffect, useRef, useState } from "preact/hooks";
import { SignIn } from "../account/sign-in";
import { ApiError, call, forget, session, upload, type Session } from "../lib/api";
import { Layout, type Note } from "../ui/layout";
import "../styles/main.css";
import type { Ask } from "./data";
import { ActionsPage } from "./actions";
import { AuditPage } from "./audit";
import { ContributionsPage } from "./contributions";
import { ErrorsPage } from "./errors";
import { FoodsPage } from "./foods";
import { KeysPage } from "./keys";
import { OverviewPage } from "./overview";
import { RatingsPage } from "./ratings";
import { ReviewPage } from "./review";
import { RoutesPage } from "./routes";
import { SurveillancePage } from "./surveillance";
import { UploadsPage } from "./uploads";
import { UptimePage } from "./uptime";
import { UsagePage } from "./usage";

const PAGES: Record<string, { title: string; Page: FunctionComponent<{ ask: Ask }> }> = {
  overview: { title: "Overview", Page: OverviewPage },
  keys: { title: "API keys", Page: KeysPage },
  foods: { title: "Foods", Page: FoodsPage },
  review: { title: "Food review", Page: ReviewPage },
  ratings: { title: "NutriMind", Page: RatingsPage },
  contributions: { title: "Contributions", Page: ContributionsPage },
  surveillance: { title: "Surveillance", Page: SurveillancePage },
  uploads: { title: "Documents", Page: UploadsPage },
  usage: { title: "Usage", Page: UsagePage },
  errors: { title: "Errors and speed", Page: ErrorsPage },
  uptime: { title: "Uptime", Page: UptimePage },
  actions: { title: "Admin actions", Page: ActionsPage },
  audit: { title: "FHIR audit", Page: AuditPage },
  routes: { title: "API", Page: RoutesPage },
};
const chosen = () => { const name = location.hash.slice(1); return name in PAGES ? name : "overview"; };

function Panel({ who, onLeave }: { who: Session; onLeave: (note: Note | null) => void }) {
  const [name, setName] = useState(chosen);
  useEffect(() => {
    const move = () => { setName(chosen()); scrollTo(0, 0); };
    addEventListener("hashchange", move);
    return () => removeEventListener("hashchange", move);
  }, []);
  const ask: Ask = useCallback(async (method, path, options) => {
    try {
      if (options?.body instanceof FormData) return await upload(path, options.body, who.token, options.onSent ?? (() => undefined));
      return await call(method, path, { ...options, token: who.token });
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) onLeave({ kind: "err", text: "Admin sign-in lasts 12 hours. Please sign in again." });
      throw error;
    }
  }, [who.token, onLeave]);
  const tabs = useRef<HTMLElement>(null);
  useEffect(() => { tabs.current?.querySelector("[aria-current]")?.scrollIntoView({ block: "nearest", inline: "center" }); }, [name]);
  const { Page } = PAGES[name]!;
  return (
    <>
      <div class="who">
        <span>Signed in as <strong>{who.email}</strong></span>
        <button type="button" class="btn btn--sm" onClick={() => { void call("POST", "/auth/logout", { token: who.token }).catch(() => undefined); onLeave({ kind: "ok", text: "Signed out." }); }}>Sign out</button>
      </div>
      <nav ref={tabs} class="admin-nav" aria-label="Admin pages">
        {Object.entries(PAGES).map(([id, p]) => <a key={id} href={`#${id}`} aria-current={id === name ? "page" : undefined}>{p.title}</a>)}
      </nav>
      <div style={{ height: "24px" }} />
      <Page key={name} ask={ask} />
    </>
  );
}

/** The API refuses everybody else whatever this page shows. Asking first only makes the reason clear. */
function Admin() {
  const [who, setWho] = useState(session);
  const [allowed, setAllowed] = useState(false);
  const [note, setNote] = useState<Note | null>(null);
  const leave = useCallback((next: Note | null) => { forget(); setAllowed(false); setNote(next); setWho(null); }, []);

  useEffect(() => {
    if (!who) return;
    call<{ user: { admin: boolean | null } }>("GET", "/auth/user", { token: who.token }).then(({ user }) => {
      if (user.admin) setAllowed(true);
      else if (user.admin === false) leave({ kind: "err", text: "Admin sign-in lasts 12 hours. Please sign in again." });
      else setNote({ kind: "err", text: `${who.email} is not an approved admin.` });
    }, (error: unknown) => {
      if (error instanceof ApiError && error.status === 401) leave({ kind: "err", text: "Your session has ended. Sign in again." });
      else setNote({ kind: "err", text: error instanceof ApiError ? error.message : "Something went wrong." });
    });
  }, [who, leave]);

  if (!who) return <SignIn admin start={note} onDone={(s) => { setNote(null); setWho(s); }} />;
  if (allowed) return <Panel who={who} onLeave={leave} />;
  return (
    <section class="narrow">
      <h1>Registry admin</h1>
      {note ? (
        <>
          <p class="note note--err" role="alert">{note.text}</p>
          <div class="actions">
            <button type="button" class="btn" onClick={() => location.reload()}>Try again</button>
            <button type="button" class="btn" onClick={() => leave(null)}>Use another account</button>
          </div>
        </>
      ) : <p class="quiet" role="status">Checking your access…</p>}
    </section>
  );
}

render(<Layout wide><Admin /></Layout>, document.getElementById("app")!);
