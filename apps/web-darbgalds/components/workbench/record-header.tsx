import type { ReactNode } from "react";
import Link from "next/link";
import { ArrowLeft } from "lucide-react";
import styles from "./record-header.module.css";

/** The heading of one record: its name, a line of facts and its actions. */
export default function RecordHeader({
  title,
  note,
  image,
  back,
  children,
  actions,
}: {
  title: ReactNode;
  /** Set small after the title, such as the legal form. */
  note?: ReactNode;
  image?: ReactNode;
  back?: { href: string; label: string };
  /** The facts, each its own element. */
  children?: ReactNode;
  actions?: ReactNode;
}) {
  return (
    <header className={styles.header}>
      {back && (
        <Link href={back.href} className={styles.back}>
          <ArrowLeft size={16} aria-hidden="true" />
          {back.label}
        </Link>
      )}
      <div className={styles.title}>
        {image}
        <h1>
          {title} {note && <small>{note}</small>}
        </h1>
      </div>
      {children && <div className={styles.facts}>{children}</div>}
      {actions && <div className={styles.actions}>{actions}</div>}
    </header>
  );
}
