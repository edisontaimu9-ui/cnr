import { useCallback, useEffect, useState } from "preact/hooks";
import { ago } from "../lib/show";
import { Dialog } from "../ui/dialog";
import { Message, type Note } from "../ui/layout";
import { overviewOf, problemOf, useLoaded, type Ask } from "./data";
import { Chips, Page, Tile } from "./parts";

type Food = { id: number; product_name: string | null; brand: string | null; barcode: string | null; source: string | null; submitted_at: string; serving_size: string | null; ingredients_text: string | null } & Record<string, unknown>;
type Source = "" | "manual" | "ocr_ai";

const SOURCES: [Source, string][] = [["", "All"], ["manual", "Typed in"], ["ocr_ai", "Label photo"]];
const NUTRIENTS: [string, string, string][] = [
  ["energy_kcal", "Energy", "kcal"], ["protein_g", "Protein", "g"], ["carbs_g", "Carbohydrate", "g"], ["sugar_g", "Sugar", "g"], ["sugars_g", "Sugars", "g"],
  ["fat_g", "Fat", "g"], ["saturated_fat_g", "Saturated fat", "g"], ["fiber_g", "Fibre", "g"], ["sodium_mg", "Sodium", "mg"], ["salt_g", "Salt", "g"],
  ["calcium_mg", "Calcium", "mg"], ["iron_mg", "Iron", "mg"], ["zinc_mg", "Zinc", "mg"], ["vitc_mg", "Vitamin C", "mg"], ["vita_rae_mcg", "Vitamin A", "µg"]];
const PAGE = 20;
const given = (v: unknown) => v !== null && v !== undefined && v !== "";

/** The declared energy should be near 4, 4 and 9 kcal per gram of protein, carbohydrate and fat. */
function mismatch(food: Food): string | null {
  const values = ["energy_kcal", "protein_g", "carbs_g", "fat_g"].map((k) => (given(food[k]) ? Number(food[k]) : NaN));
  const [kcal = NaN, protein = NaN, carbs = NaN, fat = NaN] = values;
  const sum = 4 * protein + 4 * carbs + 9 * fat;
  if (!values.every(Number.isFinite) || kcal <= 0 || Math.abs(sum - kcal) / kcal <= 0.25) return null;
  return `Check the label: it says ${Math.round(kcal)} kcal, but its protein, carbohydrate and fat add up to about ${Math.round(sum)} kcal.`;
}

function FoodCard({ food, busy, onApprove, onReject }: { food: Food; busy: boolean; onApprove: () => void; onReject: () => void }) {
  const problem = mismatch(food);
  const known = NUTRIENTS.filter(([k]) => given(food[k]));
  const name = food.product_name ?? "Unnamed product";
  return (
    <article class="card">
      <div>
        <h3>{name} <span class="pill">{food.source === "ocr_ai" ? "label photo" : food.source === "manual" ? "typed in" : food.source ?? "unknown source"}</span></h3>
        <p class="quiet">{food.brand ?? "No brand"} · Barcode {food.barcode ?? "none"}</p>
        <p class="quiet">Sent {ago(food.submitted_at)}{food.serving_size && ` · Serving ${food.serving_size}`} · Values per 100 g or ml</p>
      </div>
      {known.length ? <dl class="nutrients">{known.map(([k, label, unit]) => <div key={k}><dt>{label}</dt><dd>{String(food[k])} {unit}</dd></div>)}</dl>
        : <p class="warn">No nutrient values were sent.</p>}
      {food.ingredients_text && <p class="ingredients" tabIndex={0}>{food.ingredients_text}</p>}
      {problem && <p class="warn">{problem}</p>}
      <div class="actions">
        <button type="button" class="btn btn--primary" disabled={busy} aria-label={`Approve ${name}`} onClick={onApprove}>Approve</button>
        <button type="button" class="btn btn--danger" disabled={busy} aria-label={`Reject ${name}`} onClick={onReject}>Reject</button>
      </div>
    </article>
  );
}

function Queue({ ask, onChange }: { ask: Ask; onChange: () => void }) {
  const [source, setSource] = useState<Source>("");
  const [foods, setFoods] = useState<Food[] | null>(null);
  const [more, setMore] = useState(false);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<Note | null>(null);
  const [asking, setAsking] = useState<{ food: Food; to: "approve" | "reject" } | null>(null);
  const [reason, setReason] = useState("");

  const load = useCallback(async (from: Food[], of: Source) => {
    setBusy(true);
    try {
      // Reviewed foods leave the queue, so what is still shown is also how far we have read
      const next = (await ask<{ data: Food[] }>("GET", `/packaged/pending?limit=${PAGE}&offset=${from.length}${of && `&source=${of}`}`)).data;
      setFoods([...from, ...next.filter((f) => !from.some((g) => g.id === f.id))]);
      setMore(next.length === PAGE);
    } catch (error) { setNote({ kind: "err", text: problemOf(error) }); }
    setBusy(false);
  }, [ask]);
  useEffect(() => { void load([], source); }, [load, source]);

  async function decide() {
    if (!asking) return;
    const { food, to } = asking;
    setAsking(null);
    setBusy(true);
    try {
      await ask("POST", `/packaged/${food.id}/${to}`, { body: to === "reject" ? { reason: reason.trim() } : {} });
      setFoods((now) => now?.filter((f) => f.id !== food.id) ?? null);
      setNote({ kind: "ok", text: `"${food.product_name}" is ${to === "approve" ? "approved" : "rejected"}.` });
      onChange();
    } catch (error) { setNote({ kind: "err", text: problemOf(error) }); }
    setReason("");
    setBusy(false);
  }

  return (
    <>
      <h2>Waiting, oldest first</h2>
      <Chips label="How it was sent" options={SOURCES} value={source} onPick={(s) => { setSource(s); setFoods(null); setNote(null); }} />
      <Message note={note} />
      <div class="list">
        {foods?.map((f) => <FoodCard key={f.id} food={f} busy={busy} onApprove={() => setAsking({ food: f, to: "approve" })} onReject={() => setAsking({ food: f, to: "reject" })} />)}
        {foods && !foods.length && !more && <p class="quiet">Nothing is waiting for review.</p>}
        {more && <button type="button" class="btn" disabled={busy} onClick={() => load(foods ?? [], source)}>Show more</button>}
      </div>
      {asking?.to === "approve" && (
        <Dialog title={`Approve "${asking.food.product_name}"?`} confirm="Approve" onClose={() => setAsking(null)} onConfirm={decide}>
          Anyone searching for packaged foods will find it, with these values.
        </Dialog>
      )}
      {asking?.to === "reject" && (
        <Dialog title={`Reject "${asking.food.product_name}"?`} confirm="Reject" danger onClose={() => { setAsking(null); setReason(""); }} onConfirm={decide}>
          <div class="field">
            <label for="reason">Why? This is kept with your email.</label>
            <textarea id="reason" required minLength={3} maxLength={500} value={reason} onInput={(e) => setReason(e.currentTarget.value)} />
          </div>
        </Dialog>
      )}
    </>
  );
}

export function ReviewPage({ ask }: { ask: Ask }) {
  const from = useLoaded(() => overviewOf(ask));
  return (
    <Page title="Food review" from={from}>
      {(o) => (
        <>
          <div class="tiles">
            <Tile label="Waiting" value={o.packaged_review.pending} act />
            <Tile label="Approved" value={o.packaged_review.approved} />
            <Tile label="Rejected" value={o.packaged_review.rejected} />
          </div>
          <Queue ask={ask} onChange={from.reload} />
        </>
      )}
    </Page>
  );
}
