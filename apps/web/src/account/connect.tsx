import { useEffect, useState } from "preact/hooks";
import { ApiError, call, type Session } from "../lib/api";
import { Message, type Note } from "../ui/layout";

interface Asking { name: string; goes_to: string | null }

/** An app, such as an AI assistant, asks to use the registry as this person. Shown after signing in. */
export function Connect({ session, request, onLeave, onSignOut }: { session: Session; request: string; onLeave: () => void; onSignOut: (note: Note) => void }) {
  const [asking, setAsking] = useState<Asking | null>(null);
  const [note, setNote] = useState<Note | null>(null);
  const [busy, setBusy] = useState(false);
  const tell = (error: unknown) => setNote({ kind: "err", text: error instanceof ApiError ? error.message : "Something went wrong. Try again." });

  useEffect(() => { call<{ data: Asking }>("POST", "/connect/ask", { body: { request } }).then((r) => setAsking(r.data), tell); }, [request]);

  async function answer(allow: boolean) {
    setBusy(true);
    setNote(null);
    try {
      const { data } = await call<{ data: { to: string } }>("POST", "/connect/answer", { token: session.token, body: { request, allow } });
      onLeave(); // so that coming back here shows the account
      location.assign(data.to); // the API sends people only where the app was registered
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) onSignOut({ kind: "err", text: "Your session has ended. Sign in again to connect the app." });
      else tell(error);
      setBusy(false);
    }
  }
  return (
    <section class="narrow">
      <p class="eyebrow">Connect an app</p>
      <h1>{asking ? <>Allow {asking.name} to use Chakudya?</> : "Connect an app"}</h1>
      <p class="quiet">Signed in as <strong>{session.email}</strong></p>
      <Message note={note} />
      {asking ? (
        <div class="card">
          <p>It will be able to look up foods, use the calculators and ask questions in your name, and to read and change your food log and favourites. It gets its own key with your limits. It can't see your password or change your account.</p>
          <p class="warn">{asking.goes_to ? <>You will be sent to <strong>{asking.goes_to}</strong>. </> : <>You will be sent back to an app on this device. </>}Anybody can give an app a name, so allow it only if you have just started this yourself.</p>
          <div class="actions">
            <button type="button" class="btn btn--primary" disabled={busy} onClick={() => answer(true)}>{busy ? "One moment…" : "Allow"}</button>
            <button type="button" class="btn" disabled={busy} onClick={() => answer(false)}>Don't allow</button>
          </div>
          <p class="quiet">You can remove it at any time on your account page.</p>
        </div>
      ) : !note && <p class="quiet" role="status">Loading…</p>}
      {note && !busy && <div class="actions"><button type="button" class="btn" onClick={onLeave}>Go to my account</button></div>}
    </section>
  );
}
