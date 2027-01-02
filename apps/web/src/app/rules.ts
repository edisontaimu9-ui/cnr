/** What may be saved on the device. */

/** "file" never changes under its name. "data" does, and is asked for first. The rest is left alone. */
export function kind(path: string): "file" | "data" | "other" {
  if (path.startsWith("/assets/")) return "file";
  return path.startsWith("/images/") || path === "/search.json" || path === "/theme.js" || path === "/favicon.svg" ? "data" : "other";
}

/** Pages that are the same for everybody. An address with a question in it, as after a payment, is not. */
export const keeps = (url: URL) => !url.search && /^\/((docs|api|legal)\/.*|nutrimind\/|submit\/|support\/)?$/.test(url.pathname);
