/** How numbers and times are written. Every time is Malawi's, whatever the device says. */
const ZONE = "Africa/Blantyre";

export const number = (n: number | null | undefined) => (typeof n === "number" ? n.toLocaleString("en") : "n/a");
export const count = (n: number, word: string) => `${number(n)} ${word}${n === 1 ? "" : "s"}`;
export const day = (at: string) => new Date(at).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: ZONE });
export const clock = (at: Date) => at.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit", timeZone: ZONE });

export function ago(at: string | null): string {
  if (!at) return "never";
  const minutes = Math.max(0, (Date.now() - new Date(at).getTime()) / 60_000);
  if (minutes < 2) return "just now";
  if (minutes < 90) return `${Math.round(minutes)} min ago`;
  if (minutes < 36 * 60) return `${Math.round(minutes / 60)} h ago`;
  return `${Math.round(minutes / 1440)} days ago`;
}

/** ["Fri", "1"] for a plain date such as 2027-01-01, which is already Malawi's. */
export function weekday(date: string): [string, string] {
  const at = new Date(`${date}T00:00:00Z`);
  return [at.toLocaleDateString("en-GB", { weekday: "short", timeZone: "UTC" }), String(at.getUTCDate())];
}

export const when = (at: string) => new Date(at).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", timeZone: ZONE });
export const took = (ms: number | null) => (ms === null ? "n/a" : ms >= 1000 ? `${(ms / 1000).toFixed(1)} s` : `${Math.round(ms)} ms`);
export const lasted = (minutes: number) => (minutes >= 120 ? `${(minutes / 60).toFixed(1)} hours` : count(minutes, "minute"));
export const percent = (n: number | null) => (n === null ? "n/a" : `${n}%`);
