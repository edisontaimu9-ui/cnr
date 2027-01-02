/** What a food can have, as in infra/sql/foods.sql. Values are for 100 g. */
export type Food = { id: number; food_name: string | null; category: string | null } & Record<string, string | number | null>;
/** What is typed, as text. Empty means not known, which is not the same as 0. */
export type Draft = Record<string, string>;

type Field = [column: string, name: string, unit: string];
export const WORDS: Field[] = [["mfct_code", "Food table code", ""], ["mfct_reference", "Reference", ""], ["data_quality_flags", "Quality flags", ""]];
export const GROUPS: [string, Field[]][] = [
  ["Main values", [["kcal", "Energy", "kcal"], ["kj", "Energy", "kJ"], ["protein_g", "Protein", "g"], ["carbs_g", "Carbohydrate, available", "g"], ["fat_g", "Fat", "g"], ["fiber_g", "Fibre", "g"], ["sugar_total_g", "Sugar, total", "g"], ["safa_g", "Saturated fat", "g"], ["sodium_mg", "Sodium", "mg"]]],
  ["Minerals", [["calcium_mg", "Calcium", "mg"], ["iron_mg", "Iron", "mg"], ["zinc_mg", "Zinc", "mg"], ["magnesium_mg", "Magnesium", "mg"], ["potassium_mg", "Potassium", "mg"], ["phosphorus_mg", "Phosphorus", "mg"], ["iodine_mcg", "Iodine", "µg"], ["copper_mg", "Copper", "mg"], ["manganese_mcg", "Manganese", "µg"], ["selenium_mcg", "Selenium", "µg"]]],
  ["Vitamins", [["vita_rae_mcg", "Vitamin A (RAE)", "µg"], ["vita_re_mcg", "Vitamin A (RE)", "µg"], ["vitc_mg", "Vitamin C", "mg"], ["vitd_mcg", "Vitamin D", "µg"], ["vite_mg", "Vitamin E", "mg"], ["thiamin_mg", "Thiamin", "mg"], ["riboflavin_mg", "Riboflavin", "mg"], ["niacin_mg", "Niacin", "mg"], ["vitb6_mg", "Vitamin B6", "mg"], ["folate_mcg", "Folate", "µg"], ["vitb12_mcg", "Vitamin B12", "µg"], ["pantothenic_acid_mg", "Pantothenic acid", "mg"], ["biotin_mcg", "Biotin", "µg"]]],
  ["Other values", [["moisture_g", "Water", "g"], ["ash_g", "Ash", "g"], ["nitrogen_g", "Nitrogen", "g"], ["carb_total_g", "Carbohydrate, total", "g"], ["sugar_added_g", "Sugar, added", "g"], ["starch_g", "Starch", "g"], ["mufa_g", "Monounsaturated fat", "g"], ["pufa_g", "Polyunsaturated fat", "g"], ["cholesterol_mg", "Cholesterol", "mg"], ["phytate_mg", "Phytate", "mg"]]],
];
const TEXT = ["food_name", "category", "measure", ...WORDS.map(([k]) => k)];
const NUMBERS = ["weight_g", ...GROUPS.flatMap(([, fields]) => fields.map(([k]) => k))];
export const COLUMNS = [...TEXT, ...NUMBERS];

const SHOWN = new Map<string, Field>([["food_name", "Name", ""], ["category", "Category", ""], ["measure", "Usual measure", ""], ["weight_g", "Weight of the measure", "g"], ...WORDS, ...GROUPS.flatMap(([, fields]) => fields)].map((f) => [f[0]!, f as Field]));
/** A column as people know it: "Iron, mg". */
export const labelOf = (column: string) => { const [, name, unit] = SHOWN.get(column) ?? ["", column, ""]; return unit ? `${name}, ${unit}` : name; };

export const draftOf = (food: Food | null): Draft => Object.fromEntries(COLUMNS.map((k) => [k, food?.[k] === null || food?.[k] === undefined ? "" : String(food[k])]));

const valueOf = (draft: Draft, k: string) => { const text = draft[k]!.trim(); return text === "" ? null : NUMBERS.includes(k) ? Number(text) : text; };

/** Only what is different from before, so that a change by somebody else to another value is kept. */
export function changes(before: Draft, now: Draft): Record<string, string | number | null> {
  return Object.fromEntries(COLUMNS.filter((k) => valueOf(before, k) !== valueOf(now, k)).map((k) => [k, valueOf(now, k)]));
}

/** What looks like a slip of the finger. It is said, and can still be saved. */
export function doubts(draft: Draft): string[] {
  const n = (k: string) => valueOf(draft, k) as number | null;
  const found: string[] = [];
  const [kcal, kj, protein, carbs, fat] = ["kcal", "kj", "protein_g", "carbs_g", "fat_g"].map(n) as (number | null)[];
  if (kcal != null && kj != null && Math.abs(kj - kcal * 4.184) > Math.max(10, kcal * 0.42)) found.push(`${kcal} kcal is about ${Math.round(kcal * 4.184)} kJ, not ${kj} kJ.`);
  if (kcal != null && protein != null && carbs != null && fat != null) {
    const sum = 4 * protein + 4 * carbs + 9 * fat + 2 * (n("fiber_g") ?? 0);
    if (Math.abs(sum - kcal) > Math.max(20, kcal * 0.25)) found.push(`Protein, carbohydrate, fat and fibre add up to about ${Math.round(sum)} kcal, not ${kcal} kcal.`);
  }
  if ((protein ?? 0) + (carbs ?? 0) + (fat ?? 0) + (n("fiber_g") ?? 0) + (n("moisture_g") ?? 0) + (n("ash_g") ?? 0) > 105) found.push("The parts weigh more than the 100 g they are in.");
  for (const [part, whole, says] of [["safa_g", "fat_g", "saturated fat than fat"], ["sugar_added_g", "sugar_total_g", "added sugar than sugar"]] as const) {
    const [p, w] = [n(part), n(whole)];
    if (p != null && w != null && p > w) found.push(`There is more ${says}.`);
  }
  const printed = /\(\s*([0-9.]+)\s*g\s*\)/i.exec(draft.measure!)?.[1];
  const weight = n("weight_g");
  if (printed && weight != null && Number(printed) !== weight) found.push(`The measure says ${printed} g and its weight says ${weight} g. The API uses what the measure says.`);
  return found;
}
