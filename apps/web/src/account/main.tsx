import { render } from "preact";
import { useEffect, useState } from "preact/hooks";
import { ApiError, call, forget, remember, session, type Session, type SignedIn } from "../lib/api";
import { thisTab } from "../lib/store";
import { Layout, type Note } from "../ui/layout";
import "../styles/main.css";
import { Connect } from "./connect";
import { Console } from "./console";
import { ChoosePassword, SignIn, SOCIAL } from "./sign-in";

const CONNECT = "chakudya:connect"; // what an app asked: see connect.tsx

/** What the address brought, from an emailed link or from Google and Facebook. Taken out of the
 * address at once, so it is not left in the history or shared by accident. */
function arrival() {
  const given = new URLSearchParams(location.search);
  if (given.size) history.replaceState(null, "", location.pathname);
  const began = thisTab.get(SOCIAL);
  thisTab.set(SOCIAL, null);
  const connect = given.get("connect"); // kept while the person signs in, which can leave this page
  if (connect) thisTab.set(CONNECT, connect);
  return { link: given.get("token"), code: given.get("code"), problem: given.get("error"), began };
}

const ADMIN = "/admin/"; // the other page that offers Google and Facebook
const arrived = arrival();

/** Without the check, a link could sign a visitor in to somebody else's account. */
async function finish(code: string): Promise<Session> {
  if (!arrived.began) throw new ApiError("That sign-in began somewhere else. Please sign in here.");
  return remember(await call<SignedIn>("POST", "/auth/exchange", { body: { code } }));
}

function Account() {
  const [who, setWho] = useState(session);
  const [link, setLink] = useState(arrived.link);
  const [asked, setAsked] = useState(() => thisTab.get(CONNECT));
  const [waiting, setWaiting] = useState(Boolean(arrived.code));
  const [note, setNote] = useState<Note | null>(arrived.problem ? { kind: "err", text: arrived.problem.slice(0, 200) } : null);

  useEffect(() => {
    if (!arrived.code) return;
    finish(arrived.code)
      .then((made) => { if (arrived.began === ADMIN) location.replace(ADMIN); else setWho(made); }, (e: unknown) => setNote({ kind: "err", text: e instanceof ApiError ? e.message : "Sign-in failed. Please try again." }))
      .finally(() => setWaiting(false));
  }, []);

  function signedIn(next: Session) { setLink(null); setNote(null); setWho(next); }
  function signedOut(next: Note) { forget(); setNote(next); setWho(null); }

  if (waiting) return <p class="quiet" role="status">Signing you in…</p>;
  if (link) return <ChoosePassword link={link} onDone={signedIn} onLeave={() => setLink(null)} />;
  if (who && asked) return <Connect session={who} request={asked} onLeave={() => { thisTab.set(CONNECT, null); setAsked(null); }} onSignOut={signedOut} />;
  if (who) return <Console session={who} onSignOut={signedOut} />;
  return <SignIn start={note ?? (asked ? { kind: "ok", text: "Sign in to connect the app. If you have no account yet, create one, and then start again from the app." } : null)} onDone={signedIn} />;
}

render(<Layout><Account /></Layout>, document.getElementById("app")!);
