import { number } from "../lib/show";
import { overviewOf, useLoaded, type Ask, type Overview } from "./data";
import { Page, Tile } from "./parts";

interface Health { status: string; services: Record<string, { status: string; ms?: number; detail?: string }> }

const GOOD = new Set(["ok", "configured"]);
const SAYS: Record<string, string> = { ok: "working", configured: "set up", not_configured: "not set up", not_seen: "not seen lately" };

function Services({ health }: { health: Health }) {
  const well = health.status === "healthy";
  return (
    <div class="card">
      <strong><span class={`dot dot--${well ? "ok" : "bad"}`} style={{ display: "inline-block", marginRight: "10px" }} />{well ? "Everything needed is working" : "Something needed is not working"}</strong>
      <ul class="services">
        {Object.entries(health.services).map(([name, s]) => (
          <li key={name}>
            <span class={`dot ${s.status === "error" ? "dot--bad" : GOOD.has(s.status) ? "dot--ok" : ""}`} />
            <b>{name === "api" ? "API" : name.replace(/_/g, " ")}</b>
            <span class="quiet">{s.detail ?? SAYS[s.status] ?? s.status}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

export function OverviewPage({ ask }: { ask: Ask }) {
  const from = useLoaded<[Overview, Health]>(() => Promise.all([overviewOf(ask), ask<Health>("GET", "/health", { accept: 503 })]));
  return (
    <Page title="Overview" from={from}>
      {([o, health]) => (
        <>
          <h2>Needs attention</h2>
          <div class="tiles">
            <Tile label="Foods to review" value={o.packaged_review.pending} href="#review" act />
            <Tile label="Failed uploads" value={o.rag_ingest_jobs.failed} href="#uploads" act />
            <Tile label="Uploads waiting" value={o.rag_ingest_jobs.queued} href="#uploads" />
            <Tile label="Active API keys" value={o.api_keys.active} href="#keys" />
            <Tile label="Key requests today" value={o.api_keys.usage_today} href="#keys" />
          </div>
          <h2>Health</h2>
          <Services health={health} />
          <h2>Registry records</h2>
          <p class="quiet">{number(o.registry.reduce((sum, r) => sum + (r.count ?? 0), 0))} in all</p>
          <div class="tiles">{o.registry.map((r) => <Tile key={r.table} label={r.label} value={r.count} />)}</div>
        </>
      )}
    </Page>
  );
}
