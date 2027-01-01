/** What the text pages call things. */
export const LANGUAGES: Record<string, string> = { en: "English", ny: "Chichewa", tum: "Tumbuka", yao: "Yao", mixed: "Mixed" };
const LABELS: Record<string, string> = { FOOD: "food", CONDITION: "condition", SYMPTOM: "symptom", INTERVENTION: "intervention", NUTRIENT: "nutrient", POPULATION: "patient group", MEASUREMENT: "measurement", PHI: "identifier" };

export const language = (code: string) => LANGUAGES[code] ?? code;
export const label = (code: string) => LABELS[code] ?? code.replaceAll("_", " ");
export const tally = (of: Record<string, number>, name: (code: string) => string = label) => Object.entries(of).map(([k, n]) => `${name(k)} ${n}`).join(", ") || "none";

// The laboratory counts characters as Python does, and a browser counts some of them twice.
export const cut = (text: string, start: number, end: number) => [...text].slice(start, end).join("");
export const place = (text: string, index: number) => [...text.slice(0, index)].length;
