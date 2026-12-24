import { useLayoutEffect, useRef, type RefObject } from "react";
import { X, ArrowUpRight } from "lucide-react";
import { factsText, type CompanyFact } from "../../lib/company-facts";
import CopyButton from "../copy-button";
import CopyableFact from "./copyable-fact";
import { classes } from "@design/facts-dialog";
import { animateDialogOpen } from "../dialog-motion";

/**
 * "Rekvizīti": the register details in a modal that grows out of the button that
 * opened it and returns focus there on close.
 */
export function FactsDialog({
  open,
  opener,
  onDismiss,
  facts,
  company,
}: {
  open: boolean;
  opener: RefObject<HTMLElement | null>;
  onDismiss: () => void;
  facts: CompanyFact[];
  /** Registration number, for the UR link. */
  company: string;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  useLayoutEffect(() => {
    const popup = dialog.current;
    if (!popup) return;
    if (!open) {
      popup.close();
      return;
    }
    const origin = opener.current?.getBoundingClientRect();
    popup.showModal();
    const width = popup.getBoundingClientRect().width;
    return animateDialogOpen(popup, origin, {
      scale: origin
        ? Math.max(0.12, Math.min(0.4, origin.width / width))
        : 0.96,
      duration: 260,
    });
  }, [open]);
  return (
    <dialog
      className={classes.dialog}
      aria-labelledby="dialog-title"
      ref={dialog}
      onCancel={onDismiss}
      onClose={() => {
        onDismiss();
        opener.current?.focus({ preventScroll: true });
      }}
    >
      <div className={classes.title}>
        <h2 id="dialog-title">Rekvizīti</h2>
        <button onClick={onDismiss} aria-label="Aizvērt">
          <X size={20} />
        </button>
      </div>
      {open ? (
        <>
          <dl className={classes.facts}>
            {facts.map(([label, value]) => (
              <CopyableFact key={label} label={label} value={value || null} />
            ))}
          </dl>
          <div className={classes.actions}>
            <a
              className="text-action"
              href={`https://info.ur.gov.lv/#/legal-entity/${company}`}
              target="_blank"
              rel="noreferrer"
            >
              UR informācija <ArrowUpRight size={16} aria-hidden="true" />
            </a>
            <CopyButton label="Kopēt rekvizītus" value={factsText(facts)} />
          </div>
        </>
      ) : null}
    </dialog>
  );
}
