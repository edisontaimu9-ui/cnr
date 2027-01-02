/** Where an old link such as /#/docs/errors leads now, or null. */
export function movedTo(hash: string): string | null {
  const route = /^#\/+([\w/-]*?)\/*$/.exec(hash)?.[1];
  if (!route) return null;
  const page = /^(docs|nutrimind|submit|support|account|legal|reference)(\/|$)/.test(route);
  return page ? `/${route}/` : `/api/${route}/`;
}
