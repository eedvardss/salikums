"use client";

import { useEffect, useId, useSyncExternalStore } from "react";
import { Copy, X } from "lucide-react";

type CopyPhase = "idle" | "copied" | "failed";
const emptyFeedback: { owner: string | null; phase: CopyPhase } = {
  owner: null,
  phase: "idle",
};
let feedback = emptyFeedback;
let latestAttempt = 0;
let resetTimer: ReturnType<typeof setTimeout> | undefined;
const listeners = new Set<() => void>();
function publishFeedback(owner: string | null, phase: CopyPhase) {
  feedback = { owner, phase };
  listeners.forEach((listener) => listener());
}
function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}
const getFeedback = () => feedback;
const getServerFeedback = () => emptyFeedback;

async function writeClipboard(value: string) {
  try {
    await navigator.clipboard.writeText(value);
    return;
  } catch {
    // Older browser contexts can still support a user-initiated selection copy.
    const previousFocus = document.activeElement;
    const selection = window.getSelection();
    const ranges = selection
      ? Array.from({ length: selection.rangeCount }, (_, i) =>
          selection.getRangeAt(i).cloneRange(),
        )
      : [];
    const field = document.createElement("textarea");
    field.value = value;
    field.readOnly = true;
    field.style.cssText =
      "position:fixed;left:0;top:0;opacity:0;pointer-events:none";
    document.body.append(field);
    try {
      field.focus({ preventScroll: true });
      field.select();
      field.setSelectionRange(0, value.length);
      if (!document.execCommand("copy")) throw new Error("Copy unavailable");
    } finally {
      field.remove();
      if (previousFocus instanceof HTMLElement)
        previousFocus.focus({ preventScroll: true });
      selection?.removeAllRanges();
      ranges.forEach((range) => selection?.addRange(range));
    }
  }
}

export default function CopyButton({
  value,
  label = "Kopēt",
  compact = false,
  row = false,
  onCopied,
}: {
  value: string;
  label?: string;
  compact?: boolean;
  row?: boolean;
  onCopied?: () => void;
}) {
  const id = useId();
  const current = useSyncExternalStore(
    subscribe,
    getFeedback,
    getServerFeedback,
  );
  const phase = current.owner === id ? current.phase : "idle";
  useEffect(
    () => () => {
      if (feedback.owner === id) {
        latestAttempt++;
        clearTimeout(resetTimer);
        publishFeedback(null, "idle");
      }
    },
    [id],
  );
  const message =
    phase === "copied"
      ? "Nokopēts"
      : phase === "failed"
        ? "Neizdevās kopēt"
        : "";
  return (
    <button
      type="button"
      className={
        row
          ? "fact-copy-target animated-copy"
          : compact
            ? "icon-button copy-inline animated-copy copy-icon-only"
            : "copy-button animated-copy"
      }
      data-status={phase}
      aria-label={label}
      disabled={!value || value === "—"}
      onClick={async () => {
        const attempt = ++latestAttempt;
        clearTimeout(resetTimer);
        // Release the previous control as soon as the next copy is pressed.
        publishFeedback(id, "idle");
        let phase: CopyPhase = "copied";
        try {
          await writeClipboard(value);
        } catch {
          phase = "failed";
        }
        // A slower, earlier clipboard request must never reclaim feedback.
        if (attempt !== latestAttempt) return;
        publishFeedback(id, phase);
        if (phase === "copied") onCopied?.();
        resetTimer = setTimeout(() => publishFeedback(null, "idle"), 2000);
      }}
    >
      <span
        className={row ? "fact-copy-hint copy-feedback" : "copy-feedback"}
        aria-hidden="true"
      >
        <span className="copy-glyphs">
          <Copy
            className="copy-glyph copy-glyph-idle"
            size={14}
            strokeWidth={1.6}
          />
          <svg
            className="copy-glyph copy-glyph-success"
            width="14"
            height="14"
            viewBox="0 0 16 16"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.7"
            strokeLinecap="round"
            strokeLinejoin="round"
          >
            <path d="m3 8 3 3 7-7" pathLength="1" />
          </svg>
          <X
            className="copy-glyph copy-glyph-error"
            size={14}
            strokeWidth={1.6}
          />
        </span>
        {!compact && (
          <span className="copy-labels">
            <span data-phase="idle">{row ? "Kopēt" : label}</span>
            <span data-phase="copied">Nokopēts</span>
            <span data-phase="failed">Neizdevās</span>
          </span>
        )}
      </span>
      <span className="sr-only" role="status" aria-live="polite">
        {message}
      </span>
    </button>
  );
}
