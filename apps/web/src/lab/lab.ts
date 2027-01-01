import type { ComponentChildren } from "preact";
import type { Ask } from "../admin/data";
import { clock, day } from "../lib/show";

/** Caddy sends this path to the laboratory, so its pages and its API share one address. */
export const AT = "/lab/api";

export interface Me { name: string; role: string; permissions: string[] }

/** What every page of the laboratory gets. `id` is the part after the slash in #datasets/12. */
export interface View { ask: Ask; me: Me; can: (permission: string) => boolean; id: string }

export const words = (code: string) => code.replaceAll("_", " ");
export const at = (time: string | null | undefined) => (time ? `${day(time)}, ${clock(new Date(time))}` : "never");
export const go = (to: string) => { location.hash = to; };
export type Cell = ComponentChildren;
