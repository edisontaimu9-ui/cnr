/** The service worker: what was opened before can be read without a connection.
 *
 * Pages come from the network first, so nobody is left with an old one. Files with a hash in their name
 * never change, so they come from the cache. Nothing of an account, the admin pages or the laboratory
 * is kept, and the API is never touched. write.tsx fills in BUILD and SHELL. */
import { keeps, kind } from "./rules";

interface Waits extends Event { waitUntil(work: Promise<unknown>): void }
interface Fetches extends Waits { request: Request; respondWith(answer: Promise<Response>): void }
interface Worker {
  skipWaiting(): Promise<void>; clients: { claim(): Promise<void> }; location: Location;
  addEventListener(type: "install" | "activate", on: (e: Waits) => void): void;
  addEventListener(type: "fetch", on: (e: Fetches) => void): void;
}
const worker = self as unknown as Worker;
const BUILD = "chakudya-__BUILD__";
const SHELL = "__SHELL__".split(" ");
const PATIENCE = 6000;

worker.addEventListener("install", (e) => e.waitUntil(caches.open(BUILD).then((c) => c.addAll(SHELL)).then(() => worker.skipWaiting())));

// The old site's app was at this address too, so its saved files go as well
worker.addEventListener("activate", (e) => e.waitUntil(caches.keys().then((all) => Promise.all(all.filter((name) => name !== BUILD).map((name) => caches.delete(name)))).then(() => worker.clients.claim())));

/** Whatever the headers of the request: a script asks with other ones than the list did. */
const saved = (what: Request | string) => caches.match(what, { ignoreVary: true });

/** The answer from the network, kept for later if it is good. */
async function fetched(request: Request, keep: boolean): Promise<Response> {
  const answer = await fetch(request);
  if (keep && answer.ok && !answer.redirected) {
    const copy = answer.clone();
    void caches.open(BUILD).then((c) => c.put(request, copy)).catch(() => undefined); // the device can be full
  }
  return answer;
}

async function page(request: Request, keep: boolean): Promise<Response> {
  const network = fetched(request, keep);
  const before = keep ? await saved(request) : undefined;
  try {
    if (!before) return await network;
    return await Promise.race([network, new Promise<Response>((_, late) => setTimeout(() => late(new Error("slow")), PATIENCE))]);
  } catch {
    network.catch(() => undefined);
    return before ?? (await saved("/offline.html")) ?? Response.error();
  }
}

worker.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== worker.location.origin) return;
  const is = kind(url.pathname);
  if (is === "file") e.respondWith(saved(e.request).then((before) => before ?? fetched(e.request, true)));
  else if (e.request.mode === "navigate") e.respondWith(page(e.request, keeps(url)));
  else if (is === "data") e.respondWith(fetched(e.request, true).catch(async () => (await saved(e.request)) ?? Response.error()));
});
