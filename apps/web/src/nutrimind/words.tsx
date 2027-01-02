import type { ComponentChildren } from "preact";
import { iconFor } from "./topics";

/** An answer's simple markdown as elements: bold, italics, lists, headings, tips and nutrients.
 * The answer is only ever text, so nothing in it can become part of the page. */
interface Line { is: "h" | "p"; text: string }
interface List { is: "ul" | "ol"; items: string[] }

function blocksOf(text: string): (Line | List)[] {
  const blocks: (Line | List)[] = [];
  let open: List | null = null;
  for (const line of text.split(/\r?\n/)) {
    const heading = /^#{1,4}\s+(.*)/.exec(line);
    const item = /^\s*(?:([-*\u2022])|\d+[.)])\s+(.*)/.exec(line);
    if (item) {
      const is = item[1] ? "ul" : "ol";
      if (!open || open.is !== is) { open = { is, items: [] }; blocks.push(open); }
      open.items.push(item[2]!);
      continue;
    }
    open = null;
    if (heading) blocks.push({ is: "h", text: heading[1]! });
    else if (line.trim()) blocks.push({ is: "p", text: line });
  }
  return blocks;
}

const styled = (text: string): ComponentChildren => text.split(/(\*\*.+?\*\*|(?<!\*)\*(?![\s*]).+?\*(?!\*))/).map((part, i) =>
  i % 2 === 0 ? part : part.startsWith("**") ? <strong key={i}>{part.slice(2, -2)}</strong> : <em key={i}>{part.slice(1, -1)}</em>);

const Icon = ({ of }: { of: string }) => { const icon = iconFor(of); return icon ? <span class="nm-icon" aria-hidden="true">{icon}</span> : null; };

const ASIDE = /^(tip|note|remember|important|warning|caution)\s*[:\u2013-]\s*(.+)/i;
const ASIDES: Record<string, [icon: string, mood: string]> = { tip: ["💡", "tip"], note: ["📝", "note"], remember: ["📌", "note"] };

const NUTRIENT = /^(energy|calories?|protein|carbohydrates?|carbs|total fat|fat|saturated fat|fibre|fiber|dietary fibre|dietary fiber|sugars?|iron|zinc|calcium|magnesium|potassium|sodium|phosphorus|selenium|iodine|folate|vitamin [a-ek]|vitamin b\d{1,2}|thiamine|riboflavin|niacin|cholesterol|water)$/i;
const AMOUNT = /^\s*([A-Za-z][A-Za-z\d ]{1,24}?)\s*[:\u2013-]\s*(?:about |approximately |approx\.? |around |~)?(\d+(?:[.,]\d+)?)\s*(kcal|kj|g|mg|\u00b5g|mcg|ug|iu|%)(?![A-Za-z])\s*(.*)$/i;

/** A list that is all nutrients and amounts, which is shown as cards. */
function nutrientsIn(items: string[]) {
  const found = items.flatMap((item) => {
    const [, name = "", value = "", unit = "", rest = ""] = AMOUNT.exec(item.replace(/\*/g, "")) ?? [];
    return NUTRIENT.test(name) ? [{ name, value, unit, rest: rest.replace(/^[\s,;()-]+|[\s,;()-]+$/g, "") }] : [];
  });
  return items.length > 2 && found.length === items.length ? found : null;
}

export function Words({ text }: { text: string }) {
  return <>{blocksOf(text).map((b, i) => {
    if ("text" in b && b.is === "h") return <h3 key={i}><Icon of={b.text.replace(/\*/g, "")} />{styled(b.text)}</h3>;
    if ("text" in b) {
      const [, kind = "", says = ""] = ASIDE.exec(b.text) ?? [];
      if (!kind) return <p key={i}>{styled(b.text)}</p>;
      const [icon, mood] = ASIDES[kind.toLowerCase()] ?? ["⚠️", "warn"];
      return <div key={i} class={`nm-aside nm-aside--${mood}`}><span aria-hidden="true">{icon}</span><p>{mood === "warn" && <strong>{kind}: </strong>}{styled(says)}</p></div>;
    }
    const nutrients = b.is === "ul" && nutrientsIn(b.items);
    if (nutrients) return <dl key={i} class="nm-facts">{nutrients.map((n) => <div key={n.name}><dt><Icon of={n.name} />{n.name}</dt><dd><b>{n.value} {n.unit}</b>{n.rest && <small>{n.rest}</small>}</dd></div>)}</dl>;
    const Kind = b.is;
    return <Kind key={i}>{b.items.map((item, j) => { const lead = /^\*\*(.+?)\*\*/.exec(item)?.[1]; return <li key={j}>{lead && <Icon of={lead} />}{styled(item)}</li>; })}</Kind>;
  })}</>;
}
