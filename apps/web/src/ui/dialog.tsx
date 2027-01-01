import type { ComponentChildren } from "preact";
import { useEffect, useRef } from "preact/hooks";

/** Asks before something that cannot be undone. Escape and "cancel" both close it. */
export function Dialog({ title, children, confirm, danger = false, cancel = "Cancel", onClose, onConfirm }: {
  title: string; children: ComponentChildren; confirm: string; danger?: boolean; cancel?: string; onClose: () => void; onConfirm: () => void;
}) {
  const box = useRef<HTMLDialogElement>(null);
  useEffect(() => { box.current?.showModal(); }, []);
  return (
    <dialog ref={box} class="dialog" aria-labelledby="dialog-title" onClose={onClose}>
      <form onSubmit={(e) => { e.preventDefault(); onConfirm(); }}>
        <h2 id="dialog-title">{title}</h2>
        <div class="dialog__body">{children}</div>
        <div class="actions">
          <button type="button" class="btn" onClick={() => box.current?.close()}>{cancel}</button>
          <button type="submit" class={`btn ${danger ? "btn--danger" : "btn--primary"}`}>{confirm}</button>
        </div>
      </form>
    </dialog>
  );
}
