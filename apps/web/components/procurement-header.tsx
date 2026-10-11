"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import BrowseHeader from "./browse-header";
import styles from "./projects.module.css";

/** "Iepirkumi" title with the open-tender, contract-document and market views. */
export default function ProcurementHeader({
  view,
}: {
  view: "tenders" | "contracts" | "market";
}) {
  const params = useSearchParams();
  // A company filter carries over: contract party ↔ tender buyer.
  const company = params.get(view === "tenders" ? "buyer" : "company");
  const valid = company && /^[0-9]{11}$/.test(company) ? company : "";
  return (
    <BrowseHeader title="Iepirkumi">
      <nav className={styles.views} aria-label="Iepirkumu skati">
        <Link
          href={`/procurement/tenders${valid ? `?buyer=${valid}` : ""}`}
          aria-current={view === "tenders" ? "page" : undefined}
          scroll={false}
        >
          Atvērtie konkursi
        </Link>
        <Link
          href={`/procurement${valid ? `?company=${valid}` : ""}`}
          aria-current={view === "contracts" ? "page" : undefined}
          scroll={false}
        >
          Līgumu dokumenti
        </Link>
        <Link
          href="/procurement/market"
          aria-current={view === "market" ? "page" : undefined}
          scroll={false}
        >
          Tirgus
        </Link>
      </nav>
    </BrowseHeader>
  );
}
