import { useEffect, useState } from "preact/hooks";
import { apiBase, ApiError, call, remember, type Session, type SignedIn } from "../lib/api";
import { thisTab } from "../lib/store";
import { Message, type Note } from "../ui/layout";
import { Facebook, Google } from "../ui/icons";

export const SOCIAL = "chakudya:social";
const MIN_PASSWORD = 8;

type Mode = "signin" | "signup" | "reset";
interface Providers { google: boolean; facebook: boolean }

const said = (error: unknown) => (error instanceof ApiError ? error.message : "Something went wrong. Try again.");

function PasswordField({ id, label, hint, isNew, value, onInput }: {
  id: string; label: string; hint?: string; isNew: boolean; value: string; onInput: (v: string) => void;
}) {
  const [shown, setShown] = useState(false);
  return (
    <div class="field">
      <label for={id}>{label}</label>
      <div class="field__row">
        <input id={id} type={(shown ? "text" : "password") as "password"} value={value} required minLength={isNew ? MIN_PASSWORD : undefined}
          autoComplete={isNew ? "new-password" : "current-password"} aria-describedby={hint && `${id}-hint`}
          onInput={(e) => onInput(e.currentTarget.value)} />
        <button type="button" class="btn btn--sm" aria-pressed={shown} aria-label="Show password" onClick={() => setShown(!shown)}>{shown ? "Hide" : "Show"}</button>
      </div>
      {hint && <span class="field__hint" id={`${id}-hint`}>{hint}</span>}
    </div>
  );
}

function SocialButtons() {
  const [providers, setProviders] = useState<Providers | null>(null);
  useEffect(() => { call<Providers>("GET", "/auth/providers").then(setProviders, () => undefined); }, []);
  if (!providers?.google && !providers?.facebook) return null;
  async function go(name: "google" | "facebook") {
    // Only a sign-in that began in this tab may finish, and it returns to this page: see main.tsx
    thisTab.set(SOCIAL, location.pathname);
    location.assign(`${await apiBase()}/auth/${name}/start`);
  }
  return (
    <>
      <div class="or"><span>or</span></div>
      <div class="social">
        {providers.google && <button type="button" class="btn" onClick={() => go("google")}><Google />Continue with Google</button>}
        {providers.facebook && <button type="button" class="btn" onClick={() => go("facebook")}><Facebook />Continue with Facebook</button>}
      </div>
    </>
  );
}

const WORDS: Record<Mode, { title: string; button: string; hint?: string }> = {
  signin: { title: "Sign in", button: "Sign in" },
  signup: { title: "Create your account", button: "Email me a link", hint: "We'll email you a link to choose your password." },
  reset: { title: "Reset your password", button: "Send reset link", hint: "The link works once, for one hour." },
};

export function SignIn({ start, onDone, admin = false }: { start: Note | null; onDone: (s: Session) => void; admin?: boolean }) {
  const [mode, setMode] = useState<Mode>("signin");
  const [note, setNote] = useState(start);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const words = WORDS[mode];

  function change(next: Mode) { setMode(next); setNote(null); setPassword(""); }

  async function submit(event: Event) {
    event.preventDefault();
    setBusy(true);
    setNote(null);
    try {
      if (mode === "signin") {
        onDone(remember(await call<SignedIn>("POST", "/auth/login", { body: { email, password } })));
        return;
      }
      const path = mode === "signup" ? "/auth/signup" : "/auth/forgot-password";
      const reply = await call<{ message: string }>("POST", path, { body: { email } });
      setMode("signin");
      setNote({ kind: "ok", text: `${reply.message} Check your spam folder too.` });
    } catch (error) {
      setNote({ kind: "err", text: said(error) });
    }
    setBusy(false);
  }

  return (
    <section class="narrow">
      <p class="eyebrow">{admin ? "Admin" : "Developer account"}</p>
      <h1>{admin ? "Registry admin" : "Get an API key"}</h1>
      <p class="lead">{admin ? "For the people who run the registry. Use the account whose email was approved." : "Create a free account to make your own API keys. A key opens the full Chakudya API, from food data to clinical calculators, and shows how much you use it."}</p>
      <div class="card">
        {!admin && (
          <div class="tabs">
            <button type="button" aria-pressed={mode !== "signup"} onClick={() => change("signin")}>Sign in</button>
            <button type="button" aria-pressed={mode === "signup"} onClick={() => change("signup")}>Create account</button>
          </div>
        )}
        <h2>{words.title}</h2>
        <Message note={note} />
        <form class="form" onSubmit={submit}>
          <div class="field">
            <label for="email">Email</label>
            <input id="email" type="email" autoComplete="email" required value={email} onInput={(e) => setEmail(e.currentTarget.value.trim())} />
            {words.hint && <span class="field__hint">{words.hint}</span>}
          </div>
          {mode === "signin" && <PasswordField id="password" label="Password" isNew={false} value={password} onInput={setPassword} />}
          <button class="btn btn--primary" type="submit" disabled={busy}>{busy ? "One moment…" : words.button}</button>
        </form>
        {mode !== "reset" && <SocialButtons />}
        {mode === "signin" && <button type="button" class="link" onClick={() => change("reset")}>Forgot your password?</button>}
        {mode === "reset" && <button type="button" class="link" onClick={() => change("signin")}>Back to sign in</button>}
      </div>
    </section>
  );
}

/** Opened from the emailed link, for a new account and for a reset alike. */
export function ChoosePassword({ link, onDone, onLeave }: { link: string; onDone: (s: Session) => void; onLeave: () => void }) {
  const [password, setPassword] = useState("");
  const [note, setNote] = useState<Note | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: Event) {
    event.preventDefault();
    setBusy(true);
    setNote(null);
    try {
      onDone(remember(await call<SignedIn>("POST", "/auth/set-password", { body: { token: link, password } })));
    } catch (error) {
      setNote({ kind: "err", text: said(error) });
      setBusy(false);
    }
  }

  return (
    <section class="narrow">
      <p class="eyebrow">Developer account</p>
      <h1>Choose your password</h1>
      <div class="card">
        <Message note={note} />
        <form class="form" onSubmit={submit}>
          <PasswordField id="new-password" label="New password" hint={`At least ${MIN_PASSWORD} characters.`} isNew value={password} onInput={setPassword} />
          <button class="btn btn--primary" type="submit" disabled={busy}>{busy ? "One moment…" : "Save and sign in"}</button>
        </form>
        <button type="button" class="link" onClick={onLeave}>Back to sign in</button>
      </div>
    </section>
  );
}
