/** Browser storage that never throws: it can be full, or switched off. */
function wrap(storage: () => Storage) {
  return {
    get(key: string): string | null {
      try { return storage().getItem(key); } catch { return null; }
    },
    set(key: string, value: string | null): void {
      try {
        if (value === null) storage().removeItem(key);
        else storage().setItem(key, value);
      } catch { /* the page still works, it only forgets */ }
    },
  };
}

export const lasting = wrap(() => localStorage);
export const thisTab = wrap(() => sessionStorage);
