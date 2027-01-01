import type { ComponentChildren } from "preact";
import { useEffect, useState } from "preact/hooks";
import { problemOf, type Ask } from "../admin/data";
import { Select } from "../admin/parts";
import { number } from "../lib/show";
import { Message } from "../ui/layout";
import { Empty } from "./parts";

interface Version { version: number; row_count: number; schema_info: { columns?: { name: string }[] } }
export interface Table { id: number; name: string; version: number; columns: string[] }
interface Choice { sets: { id: number; name: string }[] | null; versions: Version[]; table: Table | null; problem: string; pickSet: (id: string) => void; pickVersion: (v: string) => void }

/** Which version of which dataset to work on. Starts with the newest version of the dataset at `first`. */
export function useTable(ask: Ask, first = 0): Choice {
  const [sets, setSets] = useState<Choice["sets"]>(null);
  const [id, setId] = useState("");
  const [versions, setVersions] = useState<Version[]>([]);
  const [version, setVersion] = useState("");
  const [problem, setProblem] = useState("");
  useEffect(() => {
    ask<{ id: number; name: string; version_count: number }[]>("GET", "/v1/datasets").then((all) => {
      const ready = all.filter((d) => d.version_count > 0);
      setSets(ready);
      setId(String((ready[first] ?? ready[0])?.id ?? ""));
    }, (error: unknown) => setProblem(problemOf(error)));
  }, [ask, first]);
  useEffect(() => {
    if (!id) return;
    let wanted = true; // another dataset may be picked before this one answers
    setVersions([]);
    ask<{ versions: Version[] }>("GET", `/v1/datasets/${id}`).then((d) => {
      if (!wanted) return;
      setVersions(d.versions);
      setVersion(String(d.versions[0]?.version ?? ""));
    }, (error: unknown) => setProblem(problemOf(error)));
    return () => { wanted = false; };
  }, [ask, id]);
  const found = versions.find((v) => String(v.version) === version);
  const table = found ? { id: Number(id), name: sets?.find((s) => String(s.id) === id)?.name ?? "", version: found.version, columns: (found.schema_info.columns ?? []).map((c) => c.name) } : null;
  return { sets, versions, table, problem, pickSet: setId, pickVersion: setVersion };
}

/** The two lists for a useTable(), then whatever needs its columns. */
export function PickTable({ of, label = "Dataset", children }: { of: Choice; label?: string; children: (table: Table) => ComponentChildren }) {
  if (of.problem) return <Message note={{ kind: "err", text: of.problem }} />;
  if (!of.sets) return <p class="quiet">Loading…</p>;
  if (!of.sets.length) return <Empty title="No data yet">Upload a file under <a href="#datasets">Datasets</a> first.</Empty>;
  return (
    <>
      <div class="form form--inline">
        <Select label={label} options={of.sets.map((s) => [String(s.id), s.name])} value={String(of.table?.id ?? "")} onPick={of.pickSet} />
        <Select label={`${label} version`} options={of.versions.map((v) => [String(v.version), `${v.version} (${number(v.row_count)} rows)`])} value={String(of.table?.version ?? "")} onPick={of.pickVersion} />
      </div>
      {of.table && children(of.table)}
    </>
  );
}

/** Boxes to tick, one for each column. */
export function Columns({ legend, columns, chosen, onChange }: { legend: string; columns: string[]; chosen: string[]; onChange: (names: string[]) => void }) {
  return (
    <fieldset class="columns">
      <legend>{legend}</legend>
      {columns.map((c) => (
        <label key={c} class="check"><input type="checkbox" checked={chosen.includes(c)} onChange={(e) => onChange(e.currentTarget.checked ? [...chosen, c] : chosen.filter((x) => x !== c))} />{c}</label>
      ))}
    </fieldset>
  );
}

// The fields below keep their own value. The form reads them when it is sent, by `name`.

export function NumberField({ name, label, value, min, max, step = 1, optional = false }: { name: string; label: string; value: number | ""; min: number; max: number; step?: number | "any"; optional?: boolean }) {
  return <div class="field"><label for={name}>{label}</label><input id={name} name={name} type="number" inputMode="decimal" required={!optional} defaultValue={String(value)} min={min} max={max} step={step} /></div>;
}
export function Tick({ name, label, on = true }: { name: string; label: string; on?: boolean }) {
  return <label class="check"><input type="checkbox" name={name} defaultChecked={on} />{label}</label>;
}
/** Folded away, but it opens when something inside stops the form from being sent. */
export function Settings({ children }: { children: ComponentChildren }) {
  return <details onInvalidCapture={(e) => { e.currentTarget.open = true; }}><summary>Settings</summary><div class="form">{children}</div></details>;
}
export const numberIn = (form: FormData, name: string) => Number(form.get(name));

/** Guesses a column from words in its name. */
export const guess = (columns: string[], words: RegExp, or = "") => columns.find((c) => words.test(c.toLowerCase())) ?? or;
export const named = (columns: string[], none?: string): [string, string][] => [...(none ? [["", none] as [string, string]] : []), ...columns.map((c): [string, string] => [c, c])];
