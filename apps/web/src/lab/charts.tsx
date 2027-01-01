import { useState } from "preact/hooks";
import { Chips } from "../admin/parts";
import { share, signed } from "./lab";

export interface Row { name: string; value: number | null | undefined; beside?: number | null }

const wide = (v: number) => ({ width: `${Math.min(100, Math.max(0.5, v * 100))}%` });

/** Shares of 1 as bars. `beside` is what to compare with, drawn in grey under each one. */
export function Bars({ rows, value, beside }: { rows: Row[]; value: string; beside?: string }) {
  return (
    <div class="bars">
      {beside && <p class="key-line"><i class="key-mark" />{value}<i class="key-mark key-mark--grey" />{beside}</p>}
      <dl>
        {rows.map((r) => (
          <div key={r.name}>
            <dt>{r.name}</dt>
            <dd><span class="bars__track"><i style={wide(r.value ?? 0)} /></span><b>{share(r.value)}</b></dd>
            {beside && <dd class="bars__grey"><span class="bars__track"><i style={wide(r.beside ?? 0)} /></span><span>{share(r.beside)}</span></dd>}
          </div>
        ))}
      </dl>
    </div>
  );
}

/** Figures on both sides of zero: to the right raises, to the left lowers. */
export function Sides({ rows }: { rows: { name: string; value: number }[] }) {
  const most = Math.max(0.0001, ...rows.map((r) => Math.abs(r.value)));
  return (
    <dl class="bars sides">
      {rows.map((r) => {
        const size = (Math.abs(r.value) / most) * 50;
        return (
          <div key={r.name}>
            <dt>{r.name}</dt>
            <dd><span class="bars__track"><i class={r.value < 0 ? "sides__less" : ""} style={{ width: `${Math.max(0.5, size)}%`, left: `${r.value < 0 ? 50 - size : 50}%` }} /></span><b>{signed(Number(r.value.toPrecision(3)))}</b></dd>
          </div>
        );
      })}
    </dl>
  );
}

// ── drawings. Sized for a phone, so their words stay readable there ──

const W = 340;

export interface Point { name: string; seen: number | null; fitted: number | null }

/** What was seen each period, and what the fitted line expects. */
export function Line({ points, label }: { points: Point[]; label: string }) {
  const all = points.flatMap((p) => [p.seen, p.fitted]).filter((v): v is number => v != null);
  if (points.length < 2 || !all.length) return null;
  const H = 210, left = 42, right = 10, top = 10, bottom = 26;
  const high = Math.max(...all) * 1.1, low = Math.max(0, Math.min(...all) * 0.9);
  const x = (i: number) => left + (i / (points.length - 1)) * (W - left - right);
  const y = (v: number) => top + (1 - (v - low) / (high - low || 1)) * (H - top - bottom);
  const path = (of: "seen" | "fitted") => points.map((p, i) => ({ v: p[of], i })).filter((p): p is { v: number; i: number } => p.v != null)
    .map((p, n) => `${n ? "L" : "M"}${x(p.i).toFixed(1)} ${y(p.v).toFixed(1)}`).join("");
  const every = Math.max(1, Math.ceil(points.length / 4));
  return (
    <figure class="drawing">
      <p class="key-line"><i class="key-mark key-mark--line" />Seen<i class="key-mark key-mark--dash" />Fitted</p>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={label}>
        {[0, 1, 2, 3].map((n) => low + ((high - low) * n) / 3).map((v) => <g key={v}><line class="drawing__grid" x1={left} x2={W - right} y1={y(v)} y2={y(v)} /><text x={left - 5} y={y(v) + 4} text-anchor="end">{share(v)}</text></g>)}
        <path class="drawing__fitted" d={path("fitted")} />
        <path class="drawing__seen" d={path("seen")} />
        {points.map((p, i) => p.seen != null && <circle key={p.name} class="drawing__dot" cx={x(i)} cy={y(p.seen)} r="4"><title>{p.name}: {share(p.seen)}</title></circle>)}
        {points.map((p, i) => (points.length - 1 - i) % every === 0 && <text key={p.name} x={Math.min(x(i), W - right - 18)} y={H - 8} text-anchor="middle">{p.name}</text>)}
      </svg>
    </figure>
  );
}

/** Rows drawn flat: [across, up, group or -1, 1 if unusual]. Many groups can't each have a colour that
 * everyone can tell apart, so one group is lit at a time. */
export function Rows({ points, groups, across, up }: { points: [number, number, number, number][]; groups: number; across: string; up: string }) {
  const [lit, setLit] = useState("0");
  if (!points.length) return null;
  const H = 260, edge = 12;
  const span = (of: number) => { const v = points.map((p) => p[of]!); const low = Math.min(...v); return { low, size: Math.max(...v) - low || 1 }; };
  const sx = span(0), sy = span(1);
  const order = [...points].sort((a, b) => Number(String(a[2]) === lit) - Number(String(b[2]) === lit));
  return (
    <figure class="drawing">
      {groups > 0 && <Chips label="Group to light up" options={Array.from({ length: groups }, (_, g): [string, string] => [String(g), `Group ${g + 1}`])} value={lit} onPick={setLit} />}
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="The rows, drawn flat. Rows alike are near each other, and unusual rows have a ring.">
        {order.map((p, i) => (
          <circle key={i} class={`${groups > 0 && String(p[2]) === lit ? "drawing__lit" : "drawing__row"} ${p[3] ? "drawing__odd" : ""}`}
            cx={(edge + ((p[0] - sx.low) / sx.size) * (W - 2 * edge)).toFixed(1)} cy={(H - edge - ((p[1] - sy.low) / sy.size) * (H - 2 * edge)).toFixed(1)} r={p[3] ? 4.5 : 3} />
        ))}
      </svg>
      <figcaption class="quiet">Across: {across}. Up: {up}. A ring marks an unusual row.</figcaption>
    </figure>
  );
}

export interface Place { name: string; centre: [number, number]; rate: number; ratio: number; status: string; cluster: string | null }

/** Centre points of areas, north up. Not a map of borders. */
export function Places({ of }: { of: Place[] }) {
  if (of.length < 2) return null;
  const H = 300, edge = 34;
  const north = of.map((p) => p.centre[0]), east = of.map((p) => p.centre[1]);
  const [n0, n1, e0, e1] = [Math.min(...north), Math.max(...north), Math.min(...east), Math.max(...east)];
  const narrow = Math.cos((((n0 + n1) / 2) * Math.PI) / 180); // a degree east is shorter than a degree north
  const size = Math.min((W - 2 * edge) / ((e1 - e0) * narrow || 1), (H - 2 * edge) / (n1 - n0 || 1));
  const x = (e: number) => W / 2 + (e - (e0 + e1) / 2) * narrow * size;
  const y = (n: number) => H / 2 - (n - (n0 + n1) / 2) * size;
  const kind = (status: string) => (status === "hotspot" ? "drawing__hot" : status === "watch" ? "drawing__lit" : "drawing__row");
  return (
    <figure class="drawing">
      <p class="key-line"><i class="key-mark key-mark--hot" />Hotspot<i class="key-mark" />Watch<i class="key-mark key-mark--grey" />Not raised</p>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Centre points of the areas. The table of all areas has the same figures.">
        {[...of].sort((a, b) => Number(a.status === "hotspot") - Number(b.status === "hotspot")).map((p) => {
          const r = 5 + Math.min(9, Math.max(0, p.ratio - 0.6) * 5);
          const toLeft = x(p.centre[1]) > W * 0.65;
          return (
            <g key={p.name}>
              <circle class={`${kind(p.status)} ${p.cluster === "high cluster" ? "drawing__odd" : ""}`} cx={x(p.centre[1])} cy={y(p.centre[0])} r={r}><title>{p.name}: {share(p.rate)}, {p.status}</title></circle>
              {p.status === "hotspot" && <text class="drawing__name" x={x(p.centre[1]) + (toLeft ? -r - 4 : r + 4)} y={y(p.centre[0]) + 4} text-anchor={toLeft ? "end" : "start"}>{p.name}</text>}
            </g>
          );
        })}
      </svg>
      <figcaption class="quiet">North is up. These are centre points, not borders. A larger dot is a higher rate, and a ring marks a local cluster of high rates.</figcaption>
    </figure>
  );
}
