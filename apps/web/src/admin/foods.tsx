import { useCallback, useEffect, useRef, useState } from "preact/hooks";
import { count } from "../lib/show";
import { Dialog } from "../ui/dialog";
import { Message, type Note } from "../ui/layout";
import { problemOf, useLoaded, type Ask } from "./data";
import { changes, doubts, draftOf, GROUPS, WORDS, type Draft, type Food } from "./food-fields";
import { FoodHistory } from "./food-history";
import { Page, Select } from "./parts";

interface Category { name: string; count: number }
const PAGE = 20;
const nameOf = (f: Food) => f.food_name ?? "Unnamed food";

/** One food, or an empty form for a new one. */
function Form({ ask, food, categories, onDone, onClose }: { ask: Ask; food: Food | null; categories: Category[]; onDone: (says: string) => void; onClose: () => void }) {
  const before = useRef(draftOf(food));
  const [draft, setDraft] = useState<Draft>(before.current);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<Note | null>(null);
  const [asking, setAsking] = useState<"leave" | "delete" | "same" | null>(null);
  const [past, setPast] = useState(false);
  const top = useRef<HTMLHeadingElement>(null);
  const changed = changes(before.current, draft);
  const any = Object.keys(changed).length > 0;
  const unsure = doubts(draft);
  const set = (k: string, v: string) => setDraft((d) => ({ ...d, [k]: v }));

  useEffect(() => { top.current?.focus(); scrollTo(0, 0); }, []);
  useEffect(() => {
    if (!any) return;
    const stay = (e: BeforeUnloadEvent) => e.preventDefault();
    addEventListener("beforeunload", stay);
    return () => removeEventListener("beforeunload", stay);
  }, [any]);

  async function work(job: () => Promise<string | null>) {
    setAsking(null);
    setBusy(true);
    setNote(null);
    try {
      const says = await job();
      if (says) return onDone(says);
    } catch (error) { setNote({ kind: "err", text: problemOf(error) }); }
    setBusy(false);
  }
  const save = (sure = false) => work(async () => {
    const name = draft.food_name!.trim();
    if (!food && !sure) {
      const like = (await ask<{ data: Food[] }>("GET", `/foods?limit=100&include_baby_foods=true&search=${encodeURIComponent(name)}`)).data;
      if (like.some((f) => nameOf(f).trim().toLowerCase() === name.toLowerCase())) { setAsking("same"); return null; }
    }
    await ask(food ? "PATCH" : "POST", food ? `/foods/${food.id}` : "/foods", { body: changed });
    return food ? `"${name}" is saved.` : `"${name}" is added.`;
  });

  const box = (k: string, label: string, unit: string) => (
    <div key={k} class="field">
      <label for={`food-${k}`}>{label}{unit && `, ${unit}`}</label>
      {unit ? <input id={`food-${k}`} type="number" min={0} step="any" inputMode="decimal" value={draft[k]} onInput={(e) => set(k, e.currentTarget.value)} />
        : <input id={`food-${k}`} maxLength={500} value={draft[k]} onInput={(e) => set(k, e.currentTarget.value)} />}
    </div>
  );
  const category = draft.category!.trim();
  return (
    <>
      <form class="form" onSubmit={(e) => { e.preventDefault(); void save(); }}>
        <h2 ref={top} tabIndex={-1}>{food ? nameOf(food) : "New food"}</h2>
        <p class="quiet">Values are for 100 g of the food. Leave a value empty if it is not known, and write 0 only if there is none.</p>
        <div class="food-fields food-fields--wide">
          <div class="field"><label for="food-food_name">Name</label><input id="food-food_name" required pattern=".*\S.*" maxLength={300} value={draft.food_name} onInput={(e) => set("food_name", e.currentTarget.value)} /></div>
          <div class="field">
            <label for="food-category">Category</label>
            <input id="food-category" list="food-categories" maxLength={200} autocomplete="off" value={draft.category} onInput={(e) => set("category", e.currentTarget.value)} />
            <datalist id="food-categories">{categories.map((c) => <option key={c.name} value={c.name} />)}</datalist>
            {category && !categories.some((c) => c.name === category) && <span class="field__hint">This will be a new category.</span>}
          </div>
          {box("measure", "Usual measure, such as 1 cup", "")}
          {box("weight_g", "Weight of that measure", "g")}
        </div>
        {GROUPS.map(([title, fields], i) => {
          const inside = <div class="food-fields">{fields.map(([k, label, unit]) => box(k, label, unit))}</div>;
          // A closed part opens if the browser will not accept something inside it
          return i ? <details key={title} onInvalidCapture={(e) => { e.currentTarget.open = true; }}><summary>{title} <span class="quiet">({fields.filter(([k]) => draft[k]).length} of {fields.length})</span></summary>{inside}</details>
            : <fieldset key={title} class="plain"><legend>{title}</legend>{inside}</fieldset>;
        })}
        <details><summary>Where the values come from</summary><div class="food-fields food-fields--wide">{WORDS.map(([k, label]) => box(k, label, ""))}</div></details>
        {unsure.length > 0 && <div class="warn"><strong>Please check</strong><ul>{unsure.map((d) => <li key={d}>{d}</li>)}</ul></div>}
        <Message note={note} />
        <div class="actions">
          <button type="submit" class="btn btn--primary" disabled={busy || !any}>{busy ? "Saving…" : food ? "Save changes" : "Add food"}</button>
          <button type="button" class="btn" disabled={busy} onClick={() => (any ? setAsking("leave") : onClose())}>Back to the list</button>
          {food && <button type="button" class="btn btn--danger" disabled={busy} onClick={() => setAsking("delete")}>Delete food</button>}
        </div>
      </form>
      {food && (
        <details onToggle={(e) => { if (e.currentTarget.open) setPast(true); }}>
          <summary>History of this food</summary>
          {past && <FoodHistory ask={ask} food={food} unsaved={any} onUndone={onDone} />}
        </details>
      )}
      {asking === "leave" && <Dialog title="Leave without saving?" confirm="Leave" danger cancel="Keep editing" onClose={() => setAsking(null)} onConfirm={onClose}>What you changed will be lost.</Dialog>}
      {asking === "same" && <Dialog title="This food is already there" confirm="Add anyway" onClose={() => setAsking(null)} onConfirm={() => void save(true)}>There is a food with the name "{draft.food_name!.trim()}". Adding it again gives two.</Dialog>}
      {asking === "delete" && food && (
        <Dialog title={`Delete "${nameOf(food)}"?`} confirm="Delete" danger onClose={() => setAsking(null)}
          onConfirm={() => void work(async () => { await ask("DELETE", `/foods/${food.id}`); return `"${nameOf(food)}" is deleted.`; })}>
          Searches and meals stop finding it at once. You can bring it back later, under Admin actions.
        </Dialog>
      )}
    </>
  );
}

function List({ ask, categories, fresh, onOpen }: { ask: Ask; categories: Category[]; fresh: number; onOpen: (food: Food) => void }) {
  const [words, setWords] = useState("");
  const [category, setCategory] = useState("");
  const [found, setFound] = useState<{ foods: Food[]; total: number } | null>(null);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<Note | null>(null);
  const latest = useRef(0);

  const load = useCallback(async (from: Food[]) => {
    const mine = ++latest.current; // a slow answer to an older search is dropped
    setBusy(true);
    try {
      const query = new URLSearchParams({ limit: String(PAGE), offset: String(from.length), include_baby_foods: "true", ...(words.trim() && { search: words.trim() }), ...(category && { category }) });
      const said = await ask<{ count: number; data: Food[] }>("GET", `/foods?${query}`);
      if (mine !== latest.current) return;
      setFound({ foods: [...from, ...said.data], total: said.count });
      setNote(null);
    } catch (error) { if (mine === latest.current) setNote({ kind: "err", text: problemOf(error) }); }
    if (mine === latest.current) setBusy(false);
  }, [ask, words, category]);
  useEffect(() => { const wait = setTimeout(() => void load([]), 300); return () => clearTimeout(wait); }, [load, fresh]);

  async function open(id: number) {
    setBusy(true);
    try { onOpen((await ask<{ data: Food }>("GET", `/foods/${id}`)).data); } catch (error) { setNote({ kind: "err", text: problemOf(error) }); }
    setBusy(false);
  }
  return (
    <>
      <div class="form form--inline" role="search">
        <div class="field"><label for="food-search">Name contains</label><input id="food-search" type="search" value={words} onInput={(e) => setWords(e.currentTarget.value)} /></div>
        <Select label="Category" options={[["", "All"], ...categories.map((c): [string, string] => [c.name, `${c.name} (${c.count})`])]} value={category} onPick={setCategory} />
      </div>
      <Message note={note} />
      {!found ? busy && <p class="quiet">Loading…</p> : (
        <>
          <p class="quiet" role="status">{found.total ? `${count(found.total, "food")}.` : "No food matches."}</p>
          <div class="list">
            {found.foods.map((f) => (
              <button key={f.id} type="button" class="entry food-row" disabled={busy} onClick={() => void open(f.id)}>
                <strong>{nameOf(f)}</strong>
                <span class="quiet">{f.category ?? "No category"} · {f.kcal ?? "?"} kcal · protein {f.protein_g ?? "?"} g · carbohydrate {f.carbs_g ?? "?"} g · fat {f.fat_g ?? "?"} g</span>
              </button>
            ))}
            {found.foods.length < found.total && <button type="button" class="btn" disabled={busy} onClick={() => void load(found.foods)}>Show more</button>}
          </div>
        </>
      )}
    </>
  );
}

export function FoodsPage({ ask }: { ask: Ask }) {
  const from = useLoaded(() => ask<{ data: Category[] }>("GET", "/foods/local-categories").then((r) => r.data));
  const [open, setOpen] = useState<Food | "new" | null>(null);
  const [note, setNote] = useState<Note | null>(null);
  const [fresh, setFresh] = useState(0);
  const reload = () => { setFresh((n) => n + 1); void from.reload(); };
  const show = (food: Food | "new" | null, says: string | null = null) => { setOpen(food); setNote(says === null ? null : { kind: "ok", text: says }); if (!food) scrollTo(0, 0); };
  return (
    <Page title="Foods" from={{ ...from, reload: async () => reload() }}>
      {(categories) => (
        <>
          <Message note={note} />
          {open && <Form ask={ask} food={open === "new" ? null : open} categories={categories} onClose={() => show(null)} onDone={(says) => { show(null, says); reload(); }} />}
          {/* Kept while a food is open, so the search is still there afterwards */}
          <div hidden={open !== null} class="list">
            <div><button type="button" class="btn btn--primary" onClick={() => show("new")}>Add a food</button></div>
            <List ask={ask} categories={categories} onOpen={show} fresh={fresh} />
          </div>
        </>
      )}
    </Page>
  );
}
