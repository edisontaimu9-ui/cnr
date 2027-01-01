import { useState } from "preact/hooks";
import { problemOf } from "../admin/data";
import { ApiError } from "../lib/api";
import { Message, type Note } from "../ui/layout";
import type { View } from "./lab";

/** For a form or a button: one thing at a time, and what went wrong with it. */
export function useSend() {
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<Note | null>(null);
  const [detail, setDetail] = useState<unknown>(null);
  async function send(work: () => Promise<void>): Promise<void> {
    setBusy(true);
    setNote(null);
    setDetail(null);
    try { await work(); } catch (error) {
      setNote({ kind: "err", text: problemOf(error) });
      if (error instanceof ApiError) setDetail(error.detail);
    }
    setBusy(false);
  }
  return { busy, note, detail, send, say: (text: string) => setNote({ kind: "err", text }) };
}

export function keep(blob: Blob, name: string) {
  const link = Object.assign(document.createElement("a"), { href: URL.createObjectURL(blob), download: name });
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 2000);
}

export function Download({ view, path, name, label }: { view: View; path: string; name: string; label: string }) {
  const { busy, note, send } = useSend();
  return (
    <>
      <div class="actions"><button type="button" class="btn btn--sm" disabled={busy} onClick={() => void send(async () => keep(await view.file("GET", path), name))}>{busy ? "Getting it…" : label}</button></div>
      <Message note={note} />
    </>
  );
}

export function FileField({ id, label, accept, onPick, optional = false }: { id: string; label: string; accept: string; onPick: (file: File | null) => void; optional?: boolean }) {
  return <div class="field"><label for={id}>{label}</label><input id={id} type="file" required={!optional} accept={accept} onChange={(e) => onPick(e.currentTarget.files?.[0] ?? null)} /></div>;
}

/** Why a file was refused, or what would be refused. */
export interface Trouble { errors?: string[]; errors_total?: number; skipped?: string[]; skipped_total?: number; identifier_lines?: string[]; identifier_lines_total?: number; identifier_types?: Record<string, number> }

export function Problems({ of }: { of: Trouble | null }) {
  if (!of) return null;
  const list = (items: string[] = [], total = 0) => <ul class="plain">{items.map((i) => <li key={i}>{i}</li>)}{total > items.length && <li>and {total - items.length} more</li>}</ul>;
  return (
    <>
      {of.identifier_lines_total ? <div class="note note--err"><b>It names or numbers people</b> in {of.identifier_lines_total} place{of.identifier_lines_total === 1 ? "" : "s"} ({Object.keys(of.identifier_types ?? {}).join(", ").toLowerCase().replaceAll("_", " ")}). The whole file is refused until they are removed.{list(of.identifier_lines, of.identifier_lines_total)}</div> : null}
      {of.errors_total ? <div class="note note--err"><b>To fix in the file:</b>{list(of.errors, of.errors_total)}</div> : null}
      {of.skipped_total ? <div class="warn"><b>Skipped:</b>{list(of.skipped, of.skipped_total)}</div> : null}
    </>
  );
}

export function Tabs({ label, tabs, open }: { label: string; tabs: [hash: string, name: string][]; open: string }) {
  return <nav class="chips" aria-label={label}>{tabs.map(([hash, name]) => <a key={hash} href={`#${hash}`} aria-current={hash === open ? "page" : undefined}>{name}</a>)}</nav>;
}
