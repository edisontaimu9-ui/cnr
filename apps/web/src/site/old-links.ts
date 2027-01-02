import { DOCS } from "../ui/layout";

const HERE = /^\/(nutrimind|submit|support|account|legal\/[a-z-]+)?\/?$/;

/** The address of a page, here or on the old site until it moves. */
export const at = (path: string) => (HERE.test(path) || path.startsWith("#") ? path : DOCS + path);

/** Where an old link such as /#/docs/errors leads now, or null. */
export function movedTo(hash: string): string | null {
  const route = /^#\/+([\w/-]*?)\/*$/.exec(hash)?.[1];
  if (!route) return null;
  const page = /^(docs|nutrimind|submit|support|account|legal|reference)(\/|$)/.test(route);
  return at(page ? `/${route}/` : `/api/${route}/`);
}
