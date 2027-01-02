import { useState } from "preact/hooks";
import { number, percent, when } from "../lib/show";
import { useLoaded, type Ask } from "./data";
import { Chips, Entry, Long, Page, Tile } from "./parts";

interface Ratings { up: number; down: number; reasons: Record<string, number>; ratings: { fid: string; created_at: string; rating: "up" | "down"; reason: string; mode: string; question: string; answer: string }[] }
type Which = "" | "up" | "down";
const REASONS: Record<string, string> = { inaccurate: "Inaccurate", incomplete: "Missing info", unclear: "Unclear", other: "Other", "": "No reason given" };

/** What people said of NutriMind's answers. Only the last word on each answer is here. */
export function RatingsPage({ ask }: { ask: Ask }) {
  const [which, setWhich] = useState<Which>("");
  const from = useLoaded(() => ask<{ data: Ratings }>("GET", `/admin/feedback?limit=200${which && `&rating=${which}`}`).then((r) => r.data), which);
  return (
    <Page title="NutriMind" from={from} choose={<Chips<Which> label="Which answers" options={[["", "All"], ["down", "Bad"], ["up", "Good"]]} value={which} onPick={setWhich} />}>
      {(r) => (
        <>
          <div class="tiles"><Tile label="Good answers" value={r.up} /><Tile label="Bad answers" value={r.down} act /><div class="tile"><b>{percent(r.up + r.down ? Math.round((r.up / (r.up + r.down)) * 100) : null)}</b><span>of rated answers were good</span></div></div>
          {r.down > 0 && <p class="quiet">Why they were bad: {Object.entries(r.reasons).map(([id, n]) => `${REASONS[id] ?? id} ${number(n)}`).join(", ")}.</p>}
          <Long items={r.ratings} none="Nobody has rated an answer yet.">
            {(x) => (
              <div key={x.fid} class="entry">
                <Entry title={x.question} mark={x.rating === "up" ? "good" : x.reason ? REASONS[x.reason] : "bad"} mood={x.rating === "up" ? "good" : "bad"}>{when(x.created_at)} · {x.mode === "both" ? "looked in everything" : x.mode === "clinical" ? "looked in clinical" : "looked in everyday"}</Entry>
                {x.answer && <details><summary>The answer</summary><p class="quiet pre">{x.answer}</p></details>}
              </div>
            )}
          </Long>
        </>
      )}
    </Page>
  );
}
