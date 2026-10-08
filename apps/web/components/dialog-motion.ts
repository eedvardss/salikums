/**
 * Grows an opened modal dialog out of the control that opened it (`origin`);
 * skipped for reduced motion. Returns a cleanup that cancels the animation.
 */
export function animateDialogOpen(
  popup: HTMLDialogElement,
  origin: DOMRect | undefined,
  { scale, duration }: { scale: number; duration: number },
) {
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  const bounds = popup.getBoundingClientRect();
  const x = origin
    ? origin.left + origin.width / 2 - bounds.left - bounds.width / 2
    : 0;
  const y = origin
    ? origin.top + origin.height / 2 - bounds.top - bounds.height / 2
    : 8;
  const animation = popup.animate(
    [
      { opacity: 0, transform: `translate(${x}px, ${y}px) scale(${scale})` },
      { opacity: 1, transform: "translate(0, 0) scale(1)" },
    ],
    { duration, easing: "cubic-bezier(0.16, 1, 0.3, 1)" },
  );
  return () => animation.cancel();
}
