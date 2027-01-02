import { useRef, useState } from "preact/hooks";
import { ApiError, call } from "../lib/api";
import { barcodeOf, isBarcode, opened } from "../lib/barcode";
import { Chips } from "../admin/parts";
import { Message, type Note } from "../ui/layout";

const MOST = 5;
const LONGEST = 900_000; // characters of one photo, about 650 KB
const NUTRIENTS: [string, string][] = [["energy_kcal", "Energy (kcal)"], ["protein_g", "Protein (g)"], ["fat_g", "Fat (g)"], ["saturated_fat_g", "Saturated fat (g)"], ["carbs_g", "Carbohydrate (g)"], ["sugar_g", "Sugars (g)"], ["fiber_g", "Fibre (g)"], ["sodium_mg", "Sodium (mg)"]];

interface Photo { id: number; url: string; barcode: string | null }
interface Reply { message?: string; needs_review?: boolean }
const digits = (text: string) => text.replace(/[\s-]/g, "");

/** The photo made small enough to send, and the barcode if it shows one. */
async function prepared(file: File): Promise<Omit<Photo, "id"> | string> {
  const photo = await opened(file);
  if (!photo) return "That file could not be opened as a photo.";
  const k = Math.min(1, 1600 / Math.max(photo.width, photo.height));
  const canvas = document.createElement("canvas");
  [canvas.width, canvas.height] = [Math.round(photo.width * k), Math.round(photo.height * k)];
  canvas.getContext("2d")!.drawImage(photo, 0, 0, canvas.width, canvas.height);
  const url = [0.8, 0.68, 0.55].map((q) => () => canvas.toDataURL("image/jpeg", q)).reduce((best, next) => (best && best.length <= LONGEST ? best : next()), "");
  const barcode = await barcodeOf(photo).catch(() => null); // it can be typed
  photo.close();
  return url.length > LONGEST ? "That photo is too detailed to send. Try another." : { url, barcode };
}

/** People can't see this field, so only a machine fills it in. */
const Trap = () => <div class="hidden" aria-hidden="true"><label>Website<input type="text" name="website" tabIndex={-1} autocomplete="off" /></label></div>;

function useSubmit(onDone: (text: string) => void) {
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<Note | null>(null);
  const say = (text: string) => setNote(text ? { kind: "err", text } : null);
  async function send(path: string, body: object, done: (r: Reply) => string) {
    setBusy(true);
    setNote(null);
    try { onDone(done(await call<Reply>("POST", path, { body, wait: 120_000 }))); } catch (error) { say(error instanceof ApiError ? error.message : "Something went wrong. Try again."); }
    setBusy(false);
  }
  return { busy, note, say, send };
}

function Photos({ onDone }: { onDone: (text: string) => void }) {
  const [photos, setPhotos] = useState<Photo[]>([]);
  const [typed, setTyped] = useState<string | null>(null); // what was typed is never replaced by what a photo says
  const [reading, setReading] = useState(0);
  const next = useRef(0);
  const camera = useRef<HTMLInputElement>(null), gallery = useRef<HTMLInputElement>(null);
  const { busy, note, say, send } = useSubmit(onDone);
  const read = photos.find((p) => p.barcode);
  const barcode = typed ?? read?.barcode ?? "";
  async function add(input: HTMLInputElement) {
    const files = [...(input.files ?? [])];
    input.value = "";
    const room = MOST - photos.length;
    say(files.length > room ? `Only ${MOST} photos can be sent, so the first ${room} were added.` : "");
    setReading(Math.min(files.length, room));
    for (const file of files.slice(0, room)) {
      const made = await prepared(file);
      if (typeof made === "string") say(made); else setPhotos((now) => [...now, { ...made, id: next.current++ }]);
      setReading((n) => n - 1);
    }
  }
  return (
    <form class="card form" aria-label="Photos of the label" onSubmit={(e) => {
      e.preventDefault();
      const website = String(new FormData(e.currentTarget).get("website") ?? "");
      if (!photos.length) return say("Add at least one photo of the label.");
      if (!isBarcode(digits(barcode))) return say("That barcode doesn't look right. Check the digits on the pack.");
      void send("/p/packaged/scan", { images: photos.map((p) => p.url), barcode: digits(barcode), website }, (r) => `Your photos were read, and the food will appear after a review.${r.needs_review ? " Some numbers were hard to read, so a reviewer will look closely." : ""}`);
    }}>
      <p class="quiet">The barcode and the nutrition label are often on different sides, so photograph each. Keep the text flat, sharp and well lit.</p>
      <input ref={camera} type="file" accept="image/*" capture="environment" hidden data-from="camera" onChange={(e) => void add(e.currentTarget)} />
      <input ref={gallery} type="file" accept="image/*" multiple hidden data-from="gallery" onChange={(e) => void add(e.currentTarget)} />
      <div class="actions">
        <button type="button" class="btn" disabled={reading > 0 || photos.length >= MOST} onClick={() => camera.current?.click()}>Take a photo</button>
        <button type="button" class="btn" disabled={reading > 0 || photos.length >= MOST} onClick={() => gallery.current?.click()}>Choose photos</button>
      </div>
      <p class="quiet" role="status">{reading > 0 ? "Preparing your photos…" : `${photos.length} of ${MOST} photos`}</p>
      {photos.length > 0 && <ul class="photos">{photos.map((p, i) => <li key={p.id}><img src={p.url} alt={`Photo ${i + 1}`} /><button type="button" aria-label={`Remove photo ${i + 1}`} onClick={() => setPhotos(photos.filter((x) => x !== p))}>✕</button></li>)}</ul>}
      <div class="field"><label for="photo-barcode">Barcode (required)</label><input id="photo-barcode" inputMode="numeric" maxLength={20} autocomplete="off" value={barcode} onInput={(e) => setTyped(e.currentTarget.value || null)} />
        <p class="field__hint">{read && typed === null ? "Read from your photo. Check that it matches the digits on the pack." : "We try to read it from your photos. If that fails, type the digits under the bars."}</p></div>
      <Trap />
      <Message note={note} />
      <div class="actions"><button class="btn btn--primary" type="submit" disabled={busy || reading > 0}>{busy ? "Reading the label…" : "Submit for review"}</button></div>
    </form>
  );
}

function Typed({ onDone }: { onDone: (text: string) => void }) {
  const [per, setPer] = useState("100g");
  const { busy, note, say, send } = useSubmit(onDone);
  const form = useRef<HTMLFormElement>(null);
  return (
    <form ref={form} class="card form" aria-label="Details from the label" onSubmit={(e) => {
      e.preventDefault();
      const body: Record<string, string | number> = { per };
      for (const [name, given] of new FormData(e.currentTarget)) {
        const text = String(given).trim();
        const nutrient = NUTRIENTS.find(([id]) => id === name);
        if (!nutrient || !text) { body[name] = text; continue; }
        const value = text.replace(",", ".");
        if (!/^\d+(\.\d+)?$/.test(value)) return say(`${nutrient[1]} must be a number.`);
        body[name] = Number(value);
      }
      body.barcode = digits(String(body.barcode));
      if (!/^\d{8,14}$/.test(body.barcode)) return say("The barcode should be 8 to 14 digits.");
      void send("/p/packaged/submit", body, (r) => `It will appear after a review.${r.needs_review ? " Its calories don't fit its protein, carbohydrate and fat closely, so please check the label again." : ""}`);
    }}>
      <div class="grid">
        <div class="field"><label for="product_name">Product name (required)</label><input id="product_name" name="product_name" type="text" required minLength={2} maxLength={120} autocomplete="off" /></div>
        <div class="field"><label for="barcode">Barcode (required)</label><input id="barcode" name="barcode" type="text" required inputMode="numeric" maxLength={20} autocomplete="off" /></div>
        <div class="field"><label for="brand">Brand</label><input id="brand" name="brand" type="text" maxLength={80} autocomplete="off" /></div>
        <div class="field"><label for="per">The label's values are per</label><select id="per" value={per} onChange={(e) => setPer(e.currentTarget.value)}><option value="100g">100 g</option><option value="100ml">100 ml</option><option value="serving">One serving</option></select></div>
        {per === "serving" && <div class="field"><label for="serving_size">Serving size (required)</label><input id="serving_size" name="serving_size" type="text" required maxLength={30} placeholder="e.g. 30g" autocomplete="off" /></div>}
      </div>
      <div class="grid">{NUTRIENTS.map(([id, name], i) => <div key={id} class="field"><label for={id}>{name}{i === 0 && " (required)"}</label><input id={id} name={id} type="text" inputMode="decimal" required={i === 0} autocomplete="off" /></div>)}</div>
      <div class="field"><label for="ingredients_text">Ingredients, as printed</label><textarea id="ingredients_text" name="ingredients_text" rows={3} maxLength={1000} /></div>
      <Trap />
      <Message note={note} />
      <div class="actions"><button class="btn btn--primary" type="submit" disabled={busy}>{busy ? "Sending…" : "Submit for review"}</button></div>
    </form>
  );
}

export function Submit() {
  const [way, setWay] = useState<"photos" | "typed">("photos");
  const [done, setDone] = useState("");
  if (done) return <div class="card" role="status"><h2>Thank you, your food was submitted</h2><p>{done}</p><div class="actions"><button type="button" class="btn btn--primary" onClick={() => setDone("")}>Submit another</button><a class="btn" href="/">Home page</a></div></div>;
  return (
    <div class="list">
      <h2>Your submission</h2>
      <Chips label="How to submit" options={[["photos", "Photograph the label"], ["typed", "Type it in"]]} value={way} onPick={setWay} />
      {way === "photos" ? <Photos onDone={setDone} /> : <Typed onDone={setDone} />}
    </div>
  );
}
