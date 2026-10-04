"use client";

import Link from "next/link";
import BrowseHeader from "./browse-header";
import { useSearchParams } from "next/navigation";
import styles from "./projects.module.css";

export default function ProjectsHeader({
  view,
}: {
  view: "overview" | "business";
}) {
  const params = useSearchParams();
  const context = new URLSearchParams();
  const q = params.get("q")?.trim().slice(0, 200);
  const company = params.get("company");
  if (q) context.set("q", q);
  if (company && /^[0-9]{11}$/.test(company)) context.set("company", company);
  const query = context.size ? `?${context}` : "";
  const currentQuery = params.size ? `?${params}` : "";

  return (
    <BrowseHeader title="Projekti">
      <nav className={styles.views} aria-label="Projektu skati">
        <Link
          href={`/projects${view === "overview" ? currentQuery : query}`}
          aria-current={view === "overview" ? "page" : undefined}
          scroll={false}
        >
          Projektu pārskats
        </Link>
        <Link
          href={`/projects/opportunities${view === "business" ? currentQuery : query}`}
          aria-current={view === "business" ? "page" : undefined}
          scroll={false}
        >
          Uzņēmumiem
        </Link>
      </nav>
    </BrowseHeader>
  );
}
