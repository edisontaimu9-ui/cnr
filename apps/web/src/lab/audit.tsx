import { useState } from "preact/hooks";
import { useLoaded } from "../admin/data";
import { Page } from "../admin/parts";
import { at, words, type View } from "./lab";
import { Empty, Words } from "./parts";

interface Event { id: number; ts: string; actor_name: string | null; role: string | null; action: string; resource_type: string | null; resource_id: string | null }
const PAGE = 100;

export function AuditPage({ ask }: View) {
  const [limit, setLimit] = useState(PAGE);
  const from = useLoaded(() => ask<Event[]>("GET", `/v1/audit?limit=${limit}`), limit);
  return (
    <Page title="Audit log" from={from}>
      {(events) => (
        <>
          <p class="lead">Who did what, newest first. Keys and what was sent are never recorded.</p>
          {events.length ? (
            <Words label="Audit log" head={["Time", "Who", "Role", "Action", "On"]} rows={events.map((e) => [at(e.ts), e.actor_name ?? (e.action.startsWith("auth.") ? "not signed in" : "the laboratory"), words(e.role ?? ""), <code>{e.action}</code>, e.resource_type ? `${words(e.resource_type)} ${e.resource_id ?? ""}` : ""])} />
          ) : <Empty title="Nothing yet" />}
          {events.length === limit && limit < 500 && <button type="button" class="btn" onClick={() => setLimit(500)}>Show more</button>}
        </>
      )}
    </Page>
  );
}
