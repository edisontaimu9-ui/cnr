import type { ComponentChildren } from "preact";
import { useState } from "preact/hooks";
import { lasting } from "../lib/store";
import { Leaf, Moon, Sun } from "./icons";

/** The docs stay at their own address until they move here. */
export const DOCS = "https://chakudya.xyz";

function ThemeButton() {
  const [theme, setTheme] = useState(document.documentElement.dataset.theme);
  const next = theme === "light" ? "dark" : "light";
  function change() {
    document.documentElement.dataset.theme = next;
    lasting.set("chakudya:theme", next);
    setTheme(next);
  }
  return (
    <button type="button" class="icon-btn" aria-label={`Switch to the ${next} theme`} onClick={change}>
      {theme === "light" ? <Moon /> : <Sun />}
    </button>
  );
}

export function Layout({ children, wide = false }: { children: ComponentChildren; wide?: boolean }) {
  return (
    <>
      <a class="skip-link" href="#main">Skip to content</a>
      <header class="header">
        <div class={`header__row ${wide ? "main--wide" : ""}`}>
          <a class="brand" href={DOCS} aria-label="Chakudya Nutrition Registry home">
            <span class="brand__mark"><Leaf /></span>
            <span>
              <span class="brand__name">Chakudya</span>
              <span class="brand__sub">Nutrition Registry</span>
            </span>
          </a>
          <nav class="header__nav" aria-label="Main">
            <a href="/nutrimind/">NutriMind</a>
            <a href={`${DOCS}/docs/getting-started/`}>Docs</a>
            <ThemeButton />
          </nav>
        </div>
      </header>
      <main id="main" class={`main ${wide ? "main--wide" : ""}`}>{children}</main>
    </>
  );
}

export interface Note { kind: "ok" | "err"; text: string }

export function Message({ note }: { note: Note | null }) {
  // Always in the page, so screen readers announce what appears in it
  return (
    <div role="status" aria-live="polite">
      {note && <p class={`note note--${note.kind}`}>{note.text}</p>}
    </div>
  );
}

export function CopyButton({ text, label, primary = false }: { text: string; label: string; primary?: boolean }) {
  const [said, setSaid] = useState("");
  async function copy() {
    try { await navigator.clipboard.writeText(text); setSaid("Copied"); } catch { setSaid("Select it and copy"); }
    setTimeout(() => setSaid(""), 2500);
  }
  return (
    <button type="button" class={`btn btn--sm ${primary ? "btn--primary" : ""}`} onClick={copy}>
      <span aria-live="polite">{said || label}</span>
    </button>
  );
}
