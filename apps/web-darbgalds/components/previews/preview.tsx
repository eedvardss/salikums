import type { ReactNode } from "react";
import Link from "next/link";
import { ArrowUpRight } from "lucide-react";
import styles from "./preview.module.css";

/** The marked row in more detail: its name, what matters, and how to open it. */
export default function Preview({
  title,
  note,
  children,
  open,
  links,
  loading = false,
}: {
  title: ReactNode;
  /** One or two quiet lines under the title. */
  note?: ReactNode;
  children?: ReactNode;
  /** The page behind the row. */
  open?: { href: string; label: string };
  /** Related pages, and official publications of the same record. */
  links?: { href: string | null; label: string }[];
  /** The next row's data is on its way; what is shown still belongs to the last one. */
  loading?: boolean;
}) {
  const others = (links ?? []).filter((link) => link.href);
  return (
    <article className={styles.preview} aria-busy={loading || undefined}>
      <h2>{title}</h2>
      {note && <div className={styles.note}>{note}</div>}
      {children}
      {(open || others.length > 0) && (
        <p className={styles.actions}>
          {open && (
            <Link href={open.href} className={styles.open}>
              {open.label}
            </Link>
          )}
          {others.map(({ href, label }) =>
            href!.startsWith("/") ? (
              <Link key={label} href={href!}>
                {label}
              </Link>
            ) : (
              <a key={label} href={href!} target="_blank" rel="noreferrer">
                {label}
                <ArrowUpRight size={14} aria-hidden="true" />
              </a>
            ),
          )}
        </p>
      )}
    </article>
  );
}

/** A quiet line in place of a preview: loading, failed or nothing marked. */
export function PreviewNote({ children }: { children: ReactNode }) {
  return (
    <p className={styles.note} role="status">
      {children}
    </p>
  );
}
