import type { LoadErrorProps } from "@shared/components/scroll-results";
import styles from "./scroll-results.module.css";

/** Part of the list could not be loaded, with a retry. */
export function LoadError({ message, retrying, onRetry }: LoadErrorProps) {
  return (
    <div className="scroll-results-error" role="alert">
      {message}{" "}
      <button
        type="button"
        className="text-button"
        disabled={retrying}
        onClick={onRetry}
      >
        {retrying ? "Ielādē…" : "Mēģināt vēlreiz"}
      </button>
    </div>
  );
}

/** Rows in the shape of the list while its first page loads. */
export function SkeletonRows() {
  return (
    <div className={styles.skeleton} aria-hidden="true">
      {[0, 1, 2, 3].map((row) => (
        <div className={styles.row} key={row}>
          <div>
            <span className={styles.title} />
            <span className={styles.detail} />
          </div>
          <span className={styles.value} />
        </div>
      ))}
    </div>
  );
}
