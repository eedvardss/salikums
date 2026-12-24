import type { LoadErrorProps } from "@shared/components/scroll-results";
import { PaneEmpty } from "@/components/workbench/pane-parts";
import styles from "./scroll-results.module.css";

/** The list could not be loaded, as a whole or only its next part, with a retry. */
export function LoadError({
  message,
  initial,
  retrying,
  onRetry,
}: LoadErrorProps) {
  const retry = (
    <button
      type="button"
      className={initial ? "button" : "text-button"}
      disabled={retrying}
      onClick={onRetry}
    >
      {retrying ? "Ielādē…" : "Mēģināt vēlreiz"}
    </button>
  );
  return initial ? (
    <PaneEmpty failed title="Saraksts nav pieejams" actions={retry}>
      {message}
    </PaneEmpty>
  ) : (
    <div className="scroll-results-error" role="alert">
      {message} {retry}
    </div>
  );
}

/** Rows in the shape of the list while its first page loads. */
export function SkeletonRows() {
  return (
    <div aria-hidden="true">
      {[0, 1, 2, 3, 4, 5].map((row) => (
        <div className={styles.row} key={row}>
          <span />
          <span />
        </div>
      ))}
    </div>
  );
}
