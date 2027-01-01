import { render, type FunctionComponent } from "preact";
import { useCallback, useEffect, useRef, useState } from "preact/hooks";
import { problemOf, type Ask } from "../admin/data";
import { ApiError, call, file as fetchFile, upload } from "../lib/api";
import { thisTab } from "../lib/store";
import { Layout, Message, type Note } from "../ui/layout";
import "../styles/main.css";
import { AccessPage } from "./access";
import { AskPage } from "./ask";
import { AuditPage } from "./audit";
import { BuilderPage } from "./builder";
import { CorporaPage } from "./corpora";
import { DatasetsPage } from "./datasets";
import { ExamplesPage } from "./examples";
import { ExperimentsPage } from "./experiments";
import { ExplorationsPage } from "./explorations";
import { HotspotsPage } from "./hotspots";
import { LinkPage } from "./link";
import { AT, words, type Me, type View } from "./lab";
import { MatchingPage } from "./matching";
import { ModelsPage } from "./models";
import { NlpPage } from "./nlp";
import { NotesPage } from "./notes";
import { OverviewPage } from "./overview";
import { PredictPage } from "./predict";
import { RegistryPage } from "./registry";
import { SummarisePage } from "./summarise";
import { TrialsPage } from "./trials";

const PAGES: Record<string, { title: string; needs?: string; Page: FunctionComponent<View> }> = {
  overview: { title: "Overview", Page: OverviewPage },
  models: { title: "Models", needs: "read:catalog", Page: ModelsPage },
  datasets: { title: "Datasets", needs: "read:datasets", Page: DatasetsPage },
  experiments: { title: "Experiments", needs: "read:experiments", Page: ExperimentsPage },
  registry: { title: "Registry", needs: "read:models", Page: RegistryPage },
  predict: { title: "Predict", needs: "predict:models", Page: PredictPage },
  explorations: { title: "Exploration", needs: "read:explorations", Page: ExplorationsPage },
  hotspots: { title: "Hotspots", needs: "read:hotspots", Page: HotspotsPage },
  matching: { title: "Food names", needs: "write:experiments", Page: MatchingPage },
  nlp: { title: "Text", needs: "read:nlp", Page: NlpPage },
  corpora: { title: "Text training", needs: "read:datasets", Page: CorporaPage },
  builder: { title: "Corpus builder", needs: "read:datasets", Page: BuilderPage },
  ask: { title: "Ask", needs: "use:llm", Page: AskPage },
  summarise: { title: "Summarise a note", needs: "summarise:llm", Page: SummarisePage },
  trials: { title: "Answer tests", needs: "read:llm", Page: TrialsPage },
  examples: { title: "Examples", needs: "read:llm", Page: ExamplesPage },
  notes: { title: "Notes", needs: "read:notes", Page: NotesPage },
  link: { title: "Registry link", needs: "read:integration", Page: LinkPage },
  audit: { title: "Audit log", needs: "read:audit", Page: AuditPage },
  access: { title: "Access", needs: "manage:keys", Page: AccessPage },
};
const KEY = "chakudya:lab"; // kept for this tab only, never for good
const place = () => { const [name = "", id = ""] = location.hash.slice(1).split("/"); return { name, id }; };

function Panel({ secret, me, onLeave }: { secret: string; me: Me; onLeave: (note: Note | null) => void }) {
  const [where, setWhere] = useState(place);
  useEffect(() => {
    const move = () => { setWhere(place()); scrollTo(0, 0); };
    addEventListener("hashchange", move);
    return () => removeEventListener("hashchange", move);
  }, []);
  const ask: Ask = useCallback(async (method, path, options) => {
    try {
      if (options?.body instanceof FormData) return await upload(path, options.body, secret, options.onSent ?? (() => undefined), AT);
      return await call(method, path, { ...options, token: secret, at: AT });
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) onLeave({ kind: "err", text: "Your key no longer works. Ask an administrator for a new one." });
      throw error;
    }
  }, [secret, onLeave]);
  const file = useCallback((method: string, path: string, body?: FormData) => fetchFile(method, path, { body, token: secret, at: AT }), [secret]);
  const can = useCallback((permission: string) => me.permissions.includes(permission), [me]);
  const pages = Object.entries(PAGES).filter(([, p]) => !p.needs || can(p.needs));
  const [name, { Page }] = pages.find(([id]) => id === where.name) ?? pages[0]!;
  const tabs = useRef<HTMLElement>(null);
  useEffect(() => { tabs.current?.querySelector("[aria-current]")?.scrollIntoView({ block: "nearest", inline: "center" }); }, [name]);
  return (
    <>
      <div class="who">
        <span>ML laboratory · <strong>{me.name}</strong> ({words(me.role)})</span>
        <button type="button" class="btn btn--sm" onClick={() => onLeave({ kind: "ok", text: "Signed out." })}>Sign out</button>
      </div>
      <nav ref={tabs} class="admin-nav" aria-label="Laboratory pages">
        {pages.map(([id, p]) => <a key={id} href={`#${id}`} aria-current={id === name ? "page" : undefined}>{p.title}</a>)}
      </nav>
      <div style={{ height: "24px" }} />
      <Page key={name} ask={ask} me={me} can={can} id={where.id} file={file} />
    </>
  );
}

function SignIn({ start, busy, onKey }: { start: Note | null; busy: boolean; onKey: (secret: string) => void }) {
  const [typed, setTyped] = useState("");
  return (
    <section class="narrow">
      <p class="eyebrow">Chakudya Nutrition Registry</p>
      <h1>Machine learning laboratory</h1>
      <p class="lead">Where nutrition data is made safe, models are trained and tested, and people decide which may be used. Predictions support a decision. They are never a diagnosis.</p>
      <form class="card form" onSubmit={(e) => { e.preventDefault(); onKey(typed.trim()); }}>
        <div class="field">
          <label for="key">Access key</label>
          <input id="key" type="password" required autocomplete="off" autocapitalize="off" spellcheck={false} value={typed} onInput={(e) => setTyped(e.currentTarget.value)} />
        </div>
        <Message note={start} />
        <button class="btn btn--primary" type="submit" disabled={busy}>{busy ? "Checking…" : "Sign in"}</button>
        <p class="quiet">An administrator gives out keys. Closing this tab signs you out.</p>
      </form>
    </section>
  );
}

function Lab() {
  const [secret, setSecret] = useState(() => thisTab.get(KEY));
  const [me, setMe] = useState<Me | null>(null);
  const [note, setNote] = useState<Note | null>(null);
  const leave = useCallback((next: Note | null) => { thisTab.set(KEY, null); setMe(null); setSecret(null); setNote(next); }, []);
  useEffect(() => {
    if (!secret) return;
    setNote(null);
    call<Me>("GET", "/v1/me", { token: secret, at: AT }).then((found) => { thisTab.set(KEY, secret); setMe(found); }, (error: unknown) => {
      leave({ kind: "err", text: error instanceof ApiError && error.status === 401 ? "That key was not accepted." : problemOf(error) });
    });
  }, [secret, leave]);
  if (secret && me) return <Panel secret={secret} me={me} onLeave={leave} />;
  return <SignIn start={note} busy={Boolean(secret)} onKey={setSecret} />;
}

render(<Layout wide><Lab /></Layout>, document.getElementById("app")!);
