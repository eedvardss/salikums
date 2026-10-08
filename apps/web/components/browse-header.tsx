import type { ReactNode } from "react";
import styles from "./browse-header.module.css";

export default function BrowseHeader({
  title,
  children,
}: {
  title: string;
  children?: ReactNode;
}) {
  return (
    <header className={styles.header}>
      <h1>{title}</h1>
      {children && <div className={styles.actions}>{children}</div>}
    </header>
  );
}

/** Suspense fallback for a browse page while its client view loads. */
export function BrowseLoading({
  title,
  message,
}: {
  title: string;
  message: string;
}) {
  return (
    <main id="main" className="browse-page">
      <BrowseHeader title={title} />
      <p role="status">{message}</p>
    </main>
  );
}
