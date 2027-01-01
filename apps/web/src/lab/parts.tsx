import type { ComponentChildren } from "preact";
import type { Cell } from "./lab";

/** A table of words, read from the left. The first column names the row. */
export function Words({ label, head, rows }: { label: string; head: string[]; rows: Cell[][] }) {
  return (
    <div class="scroll" tabIndex={0} role="region" aria-label={label}>
      <table class="table--words">
        <thead><tr>{head.map((h) => <th key={h} scope="col">{h}</th>)}</tr></thead>
        <tbody>{rows.map((row, i) => <tr key={i}>{row.map((cell, j) => (j ? <td key={j}>{cell}</td> : <th key={j} scope="row">{cell}</th>))}</tr>)}</tbody>
      </table>
    </div>
  );
}

export const Empty = ({ title, children }: { title: string; children?: ComponentChildren }) => (
  <div class="card"><h3>{title}</h3>{children && <p class="quiet">{children}</p>}</div>
);

export function Figure({ label, children, note }: { label: string; children: ComponentChildren; note?: string }) {
  return <div class="tile"><b>{children}</b><span>{label}{note && `, ${note}`}</span></div>;
}

export const Warnings = ({ of }: { of: string[] | undefined }) => <>{of?.map((w) => <p key={w} class="warn">{w}</p>)}</>;

export const Limits = ({ of }: { of: string[] | undefined }) => (of?.length ? <><h2>Limits of this result</h2><ul class="plain">{of.map((l) => <li key={l}>{l}</li>)}</ul></> : null);
