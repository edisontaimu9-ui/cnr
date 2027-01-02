import { useEffect, useRef, useState } from "preact/hooks";
import { ApiError, call } from "../lib/api";
import { number } from "../lib/show";

/** A green dot when the API says it is well. Nothing is said when it does not. */
export function Health() {
  const [well, setWell] = useState(false);
  useEffect(() => { void call<{ status: string }>("GET", "/health").then((h) => setWell(h.status === "healthy"), () => undefined); }, []);
  return <i class={`dot ${well ? "dot--ok" : ""}`} title={well ? "The API is working" : undefined} />;
}

const COUNTED: [string, string, string][] = [
  ["foods", "foods", "in our own food composition table"], ["growth", "WHO growth reference points", "across ten reference tables"], ["packaged", "packaged foods", "sent in by people and reviewed"],
  ["glycaemic", "glycaemic index entries", "each with its citation"], ["exchange", "exchange list items", "standard and therapeutic lists"], ["renal", "renal foods", "for planning renal diets"],
  ["formulas", "enteral formulas", "for tube feeding"], ["interactions", "drug-nutrient interactions", "to check medicines against"], ["life_stages", "life stages", "with dietary reference intakes"]];

export function Numbers() {
  const [found, setFound] = useState<Record<string, number> | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => { void call<{ data: Record<string, number> }>("GET", "/p/numbers").then((r) => setFound(r.data), () => setFailed(true)); }, []);
  if (failed || (found && !Object.keys(found).length)) return <p class="quiet">The numbers can't be read right now.</p>;
  if (!found) return <p class="quiet" role="status">Counting…</p>;
  return <dl class="counts">{COUNTED.map(([id, name, note]) => found[id] && <div key={id}><dt>{name}<small>{note}</small></dt><dd>{number(found[id])}</dd></div>)}</dl>;
}

type Food = Record<string, string | number | null | undefined>;
interface Found { data: Food; source: string; attribution?: string }
const NUTRIENTS: [string, string, string][] = [["energy_kcal", "Energy", "kcal"], ["protein_g", "Protein", "g"], ["carbs_g", "Carbohydrate", "g"], ["fat_g", "Fat", "g"], ["fiber_g", "Fibre", "g"], ["iron_mg", "Iron", "mg"], ["calcium_mg", "Calcium", "mg"]];
const IDEAS = ["nsima", "beans", "tomato", "rice", "potatoes"];

export function Lookup() {
  const [typed, setTyped] = useState("");
  const [state, setState] = useState<{ food?: Found; says?: string }>({});
  const latest = useRef(0);
  async function find(food: string) {
    const q = food.trim();
    if (!q) return;
    const mine = ++latest.current; // a slow answer to an older question is dropped
    setState({ says: `Looking up “${q}”…` });
    const next = await call<Found>("GET", `/p/foods/lookup?q=${encodeURIComponent(q)}`).then((found) => ({ food: found }), (error: unknown) => ({ says: error instanceof ApiError && error.status === 404 ? `Nothing is called “${q}”. Try another name.` : error instanceof ApiError ? error.message : "Something went wrong. Try again." }));
    if (mine === latest.current) setState(next);
  }
  const { food } = state;
  return (
    <div class="card">
      <form class="form form--inline" role="search" onSubmit={(e) => { e.preventDefault(); void find(typed); }}>
        <div class="field"><label for="food">Food</label><input id="food" type="search" required maxLength={100} placeholder="e.g. nsima" value={typed} onInput={(e) => setTyped(e.currentTarget.value)} /></div>
        <button class="btn btn--primary" type="submit">Look it up</button>
      </form>
      <div class="chips" role="group" aria-label="Ideas">{IDEAS.map((i) => <button key={i} type="button" onClick={() => { setTyped(i); void find(i); }}>{i}</button>)}</div>
      <div aria-live="polite">
        {state.says && <p class="quiet">{state.says}</p>}
        {food && (
          <div class="label">
            <h3>{food.data.food_name ?? food.data.name}</h3>
            <p class="quiet">{[food.data.measure && `Per ${food.data.measure}`, food.data.category].filter(Boolean).join(" · ")}</p>
            <dl class="numbers">{NUTRIENTS.filter(([id]) => typeof food.data[id] === "number").map(([id, name, unit]) => <div key={id}><dt>{name}</dt><dd>{food.data[id]} <small>{unit}</small></dd></div>)}</dl>
            <p class="quiet">{food.attribution ?? "From the registry's own food table."}</p>
          </div>
        )}
      </div>
    </div>
  );
}
