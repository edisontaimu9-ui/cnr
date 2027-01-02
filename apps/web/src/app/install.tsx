import { useEffect, useState } from "preact/hooks";

interface Offer extends Event { prompt(): Promise<void>; userChoice: Promise<{ outcome: string }> }
let offer: Offer | null = null;
const CHANGED = "chakudya-install";

/** Starts the service worker, and catches the browser's offer to install, which comes once and early. */
export function startApp(): void {
  addEventListener("beforeinstallprompt", (e) => { e.preventDefault(); offer = e as Offer; dispatchEvent(new Event(CHANGED)); });
  addEventListener("appinstalled", () => { offer = null; dispatchEvent(new Event(CHANGED)); });
  if ("serviceWorker" in navigator) addEventListener("load", () => void navigator.serviceWorker.register("/sw.js").catch(() => undefined));
}

/** Shown only where the browser can install it. */
export function Install() {
  const [, draw] = useState(0);
  useEffect(() => {
    const change = () => draw((n) => n + 1);
    addEventListener(CHANGED, change);
    return () => removeEventListener(CHANGED, change);
  }, []);
  if (!offer) return null;
  return <button type="button" class="btn btn--sm" onClick={() => { const now = offer; offer = null; draw((n) => n + 1); void now?.prompt(); }}>Install the app</button>;
}
