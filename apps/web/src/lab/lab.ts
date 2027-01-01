import type { ComponentChildren } from "preact";
import type { Ask } from "../admin/data";
import { clock, day } from "../lib/show";

/** Caddy sends this path to the laboratory, so its pages and its API share one address. */
export const AT = "/lab/api";

export interface Me { name: string; role: string; permissions: string[] }

/** What every page of the laboratory gets. `id` is the part after the slash in #datasets/12. */
export interface View { ask: Ask; me: Me; can: (permission: string) => boolean; id: string; file: (method: string, path: string, body?: FormData) => Promise<Blob> }

export const words = (code: string) => code.replaceAll("_", " ");
/** The laboratory keeps UTC, and a few of its answers leave the Z off. */
const utc = (time: string) => (/(Z|[+-]\d\d:\d\d)$/.test(time) ? time : `${time}Z`);
export const at = (time: string | null | undefined) => (time ? `${day(utc(time))}, ${clock(new Date(utc(time)))}` : "never");
export const go = (to: string) => { location.hash = to; };
export type Cell = ComponentChildren;

/** A figure as the laboratory rounded it, and a share of 1 as a percentage. */
export const fig = (n: number | null | undefined) => (n == null ? "n/a" : String(n));
export const share = (n: number | null | undefined) => (n == null ? "n/a" : `${(100 * n).toFixed(1)}%`);
export const range = (of: number[] | null | undefined, show = fig) => (of ? `${show(of[0])} to ${show(of[1])}` : "n/a");
export const signed = (n: number | null | undefined) => (n == null ? "n/a" : `${n > 0 ? "+" : ""}${n}`);
