import type { MouseEvent } from "react";

/**
 * Runs `action` in place of following a link. Clicks with a modifier key are left
 * to the browser, which opens the link in a new tab or window.
 */
export function onPlainClick(event: MouseEvent, action: () => void) {
  if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
  event.preventDefault();
  action();
}
