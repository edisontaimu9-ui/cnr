import { useState } from "preact/hooks";
import { ago, count, lasted, number, percent, took, when } from "../lib/show";
import { useLoaded, type Ask } from "./data";
import { Chips, Entry, Long, Page, Storage, type Mood } from "./parts";

interface Service { checks: number; errors: number; uptime_pct: number | null; avg_ms: number | null; p95_ms: number | null; max_ms: number | null; required: boolean }
interface Incident { started_at: string; ongoing: boolean; duration_minutes: number; failing_services: string[]; detail?: string | null }
interface History {
  available: boolean; storage_enabled: boolean; truncated?: boolean; note?: string;
  uptime_pct: number | null; coverage_pct: number | null;
  current: { at: string; status: string; stale: boolean } | null;
  services: Record<string, Service>; incidents: Incident[]; daily: { day: string; checks: number; healthy: number; uptime_pct: number }[];
}
type Hours = "24" | "168" | "720";

const mood = (uptime: number | null): Mood | undefined => (uptime === null ? undefined : uptime >= 99.9 ? "good" : uptime >= 99 ? "fair" : "bad");
const words = (name: string) => (name === "api" ? "API" : name.charAt(0).toUpperCase() + name.slice(1).replace(/_/g, " "));
const date = (day: string) => new Date(`${day}T00:00:00Z`).toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short", timeZone: "UTC" });

const Figure = ({ label, value }: { label: string; value: string }) => <div class="tile"><b>{value}</b><span>{label}</span></div>;

export function UptimePage({ ask }: { ask: Ask }) {
  const [hours, setHours] = useState<Hours>("24");
  const from = useLoaded(() => ask<{ data: History }>("GET", `/admin/health-history?hours=${hours}`).then((r) => r.data), hours);
  return (
    <Page title="Uptime" from={from} choose={<Chips label="Period" options={[["24", "24 hours"], ["168", "7 days"], ["720", "30 days"]]} value={hours} onPick={setHours} />}>
      {(h) => (
        <>
          <Storage of={h} />
          <div class="tiles">
            <Figure label="At the last check" value={!h.current ? "n/a" : h.current.status === "healthy" ? "Healthy" : "Degraded"} />
            <Figure label="Uptime" value={percent(h.uptime_pct)} />
            <Figure label="Checks that ran" value={percent(h.coverage_pct)} />
          </div>
          {!h.current ? <p class="quiet">No checks in this period.</p>
            : h.current.stale ? <p class="warn">The last check was {ago(h.current.at)}. One should run every 5 minutes, so the worker may have stopped.</p>
              : <p class="quiet">Last check {ago(h.current.at)}, one every 5 minutes.</p>}
          <h2>Outages</h2>
          <Long items={h.incidents} none="No outages in this period.">
            {(i) => (
              <Entry key={i.started_at} title={i.failing_services.map(words).join(", ") || "Unknown"} mark={i.ongoing ? "still down" : "over"} mood={i.ongoing ? "bad" : "good"}>
                From {when(i.started_at)}, for {lasted(i.duration_minutes)}{i.detail && ` · ${i.detail}`}
              </Entry>
            )}
          </Long>
          <h2>Services</h2>
          <Long items={Object.entries(h.services)} step={20} none="No checks in this period.">
            {([name, s]) => (
              <Entry key={name} title={words(name)} mark={percent(s.uptime_pct)} mood={mood(s.uptime_pct)} bar={s.uptime_pct ?? undefined}>
                {s.checks ? `${count(s.checks, "check")}, ${number(s.errors)} failed` : "Set up, but not checked, as checks would use up its quota"}{s.avg_ms !== null && ` · average ${took(s.avg_ms)}, slowest ${took(s.max_ms)}`}{!s.required && " · not essential"}
              </Entry>
            )}
          </Long>
          <h2>By day</h2>
          <Long items={[...h.daily].reverse()} none="No days recorded.">
            {(d) => <Entry key={d.day} title={date(d.day)} mark={percent(d.uptime_pct)} mood={mood(d.uptime_pct)} bar={d.uptime_pct}>{number(d.healthy)} of {count(d.checks, "check")} healthy</Entry>}
          </Long>
        </>
      )}
    </Page>
  );
}
