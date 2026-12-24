import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { animateDialogOpen } from "./dialog-motion";

/**
 * The header search dialog: opened by its button or ⌘K / Ctrl+K, it grows out
 * of the button and returns focus to wherever it was opened from.
 */
export function useSearchDialog() {
  const [open, setOpen] = useState(false);
  const dialog = useRef<HTMLDialogElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const opener = useRef<HTMLElement | null>(null);

  function openFrom(element: HTMLElement) {
    opener.current = element;
    setOpen(true);
  }
  useEffect(() => {
    function onShortcut(event: KeyboardEvent) {
      if (
        (event.metaKey || event.ctrlKey) &&
        event.key.toLowerCase() === "k" &&
        !document.querySelector("dialog[open]")
      ) {
        event.preventDefault();
        openFrom(document.activeElement as HTMLElement);
      }
    }
    document.addEventListener("keydown", onShortcut);
    return () => document.removeEventListener("keydown", onShortcut);
  }, []);
  useLayoutEffect(() => {
    const popup = dialog.current;
    if (!popup) return;
    if (!open) {
      popup.close();
      return;
    }
    popup.showModal();
    input.current?.focus({ preventScroll: true });
    return animateDialogOpen(popup, button.current?.getBoundingClientRect(), {
      scale: 0.25,
      duration: 240,
    });
  }, [open]);

  return {
    open,
    openFrom,
    close: () => setOpen(false),
    /** The dialog has closed, by any route including the browser's own. */
    onClosed: () => {
      setOpen(false);
      opener.current?.focus({ preventScroll: true });
    },
    dialog,
    button,
    input,
  };
}
