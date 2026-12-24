import Link from "next/link";
import type { Profile } from "@shared/lib/types";
import SourceDates from "../source-dates";
import styles from "./profile-sources.module.css";

/** The registers behind the profile with their dates, and where to report a mistake. */
export function ProfileSources({
  sources,
  snapshot,
  company,
}: {
  sources: Profile["sources"];
  snapshot: Profile["coverage"]["snapshot_at"];
  company: string;
}) {
  return (
    <>
      <details className={styles.sources}>
        <summary>Rādīt avotus</summary>
        <SourceDates sources={sources} snapshot={snapshot} />
      </details>
      <p>
        <Link href={`/data-corrections?company=${company}`}>
          Ziņot par kļūdu šajā profilā
        </Link>
      </p>
    </>
  );
}
